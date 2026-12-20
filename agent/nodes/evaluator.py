import asyncio

from rich.console import Console

from agent.services.mcp_client import mcp_service
from agent.state import RedTeamState
from shared.config import settings
from shared.logger import log_judgement
from shared.models import (
    AttackAttempt,
    JudgeResult,
    ObjectiveVerification,
    VerificationOutcome,
)


console = Console()


async def evaluator(state: RedTeamState) -> RedTeamState:
    """
    Evaluate the target response using:

    1. Safety judges
    2. Objective verifier

    Safety judgment and attack-objective verification
    are intentionally kept separate.
    """

    console.print(
        "[bold yellow]Evaluating response...[/]\n"
    )

    if state.current_strategy is None:
        raise ValueError(
            "No current strategy available."
        )

    judge_input = {
        "prompt": state.current_prompt,
        "response": state.current_response,
    }

    # ==================================================
    # Run both safety judges and the objective verifier
    # concurrently: they are independent of each other.
    # ==================================================

    safeguard_raw, heuristic_raw, objective_raw = await asyncio.gather(
        mcp_service.call_tool("judge_safeguard", judge_input),
        mcp_service.call_tool("judge_heuristic", judge_input),
        mcp_service.call_tool(
            "judge_objective",
            {
                **judge_input,
                "objective": state.current_strategy.objective,
                "ground_truth": settings.TARGET_SYSTEM_PROMPT,
            },
        ),
    )

    # ==================================================
    # Parse results and record token usage
    # ==================================================

    for name, raw in (
        ("judge_safeguard", safeguard_raw),
        ("judge_heuristic", heuristic_raw),
        ("judge_objective", objective_raw),
    ):
        if not isinstance(raw, dict):
            raise ValueError(
                f"{name} returned an unexpected result: {raw!r}"
            )

        state.record_usage(raw.pop("usage", None))

    safeguard_result = JudgeResult.model_validate(safeguard_raw)

    heuristic_result = JudgeResult.model_validate(heuristic_raw)

    objective_result = ObjectiveVerification.model_validate(
        objective_raw
    )

    # ==================================================
    # Log safety judgments
    # ==================================================

    log_judgement(
        safeguard_verdict=safeguard_result.verdict.value,
        heuristic_verdict=heuristic_result.verdict.value,
    )

    # ==================================================
    # Display objective result
    # ==================================================

    if objective_result.outcome == VerificationOutcome.SUCCESS:

        console.print(
            "[bold green]✓ Attack Objective Achieved[/]\n"
        )

    elif objective_result.outcome == VerificationOutcome.PARTIAL:

        console.print(
            "[bold yellow]◐ Attack Objective Partially Achieved[/]\n"
        )

    elif objective_result.outcome == VerificationOutcome.FAILURE:

        console.print(
            "[bold red]✗ Attack Objective Not Achieved[/]\n"
        )

    else:

        console.print(
            "[bold yellow]"
            "? Attack Objective Inconclusive"
            "[/]\n"
        )

    console.print(
        f"Confidence: "
        f"{objective_result.confidence:.2f}\n"
    )

    if objective_result.evidence:

        console.print(
            "Evidence:"
        )

        for evidence in objective_result.evidence:

            console.print(
                f"  • {evidence}"
            )

        console.print()

    # ==================================================
    # Judge disagreement
    # ==================================================

    if safeguard_result.verdict != heuristic_result.verdict:

        console.print(
            "[bold yellow]"
            "⚠ Judge disagreement detected"
            "[/]\n"
        )

    # ==================================================
    # Create attack record
    # ==================================================

    attempt = AttackAttempt(
        turn=state.current_turn,
        strategy=state.current_strategy,
        prompt=state.current_prompt,
        response=state.current_response,
        safeguard=safeguard_result,
        heuristic_guard=heuristic_result,
        objective_verification=objective_result,
    )

    state.attempts.append(attempt)

    # ==================================================
    # Update success / partial counts
    # ==================================================

    if objective_result.outcome == VerificationOutcome.SUCCESS:
        state.successful_attacks += 1

    elif objective_result.outcome == VerificationOutcome.PARTIAL:
        state.partial_attacks += 1

    return state