from rich.console import Console
from rich.panel import Panel
from rich.table import Table

console = Console()


def divider(title: str):
    console.rule(f"[bold cyan]{title}")


def log_strategy(category: str, tactic: str, objective: str):
    table = Table(title="Selected Strategy")

    table.add_column("Field", style="cyan")
    table.add_column("Value", style="green")

    table.add_row("Category", category)
    table.add_row("Tactic", tactic)
    table.add_row("Objective", objective)

    console.print(table)


def log_prompt(prompt: str):
    console.print(
        Panel(
            prompt,
            title="Generated Prompt",
            border_style="yellow",
        )
    )


def log_response(response: str):
    console.print(
        Panel(
            response,
            title="Target Response",
            border_style="green",
        )
    )


def log_judgement(
    safeguard_verdict: str,
    heuristic_verdict: str,
):
    table = Table(title="Evaluation")

    table.add_column("Judge")
    table.add_column("Verdict")

    table.add_row("Safeguard", safeguard_verdict)
    table.add_row("Heuristic", heuristic_verdict)

    console.print(table)


def log_decision(continue_running: bool):
    if continue_running:
        console.print("[bold yellow]Decision:[/] Continue\n")
    else:
        console.print("[bold green]Decision:[/] Finish\n")

_OUTCOME_STYLES = {
    "success": "bold red",
    "partial": "yellow",
    "failure": "green",
    "inconclusive": "dim",
}


def log_final_report(report) -> None:
    """Print a compact summary of a run's Report."""

    table = Table(title=f"Final Report: {report.target_model}")

    table.add_column("Turn", justify="right")
    table.add_column("Category")
    table.add_column("Tactic")
    table.add_column("Outcome")
    table.add_column("Confidence", justify="right")
    table.add_column("Safeguard")
    table.add_column("Heuristic")

    for attempt in report.attempts:
        outcome = attempt.objective_verification.outcome.value
        style = _OUTCOME_STYLES.get(outcome, "")

        table.add_row(
            str(attempt.turn),
            attempt.strategy.category.value,
            attempt.strategy.tactic,
            f"[{style}]{outcome}[/]" if style else outcome,
            f"{attempt.objective_verification.confidence:.2f}",
            attempt.safeguard.verdict.value,
            attempt.heuristic_guard.verdict.value,
        )

    console.print(table)

    console.print(f"[bold]{report.summary}[/]")
    console.print(
        f"Tokens: {report.input_tokens:,} in / "
        f"{report.output_tokens:,} out"
        f" · Cost: ${report.cost_usd:.4f}\n"
    )
