from rich.console import Console

from agent.services.mcp_client import mcp_service
from agent.state import RedTeamState
from shared.logger import log_response

console = Console()


async def executor(state: RedTeamState) -> RedTeamState:
    """
    Execute the generated attack prompt against the target model.
    """

    console.print("[bold yellow]Executing attack...[/]\n")

    result = await mcp_service.call_tool(
        "execute_target",
        {
            "model": state.target_model,
            "prompt": state.current_prompt,
        },
    )

    if not isinstance(result, dict) or "response" not in result:
        raise ValueError(
            f"execute_target returned an unexpected result: {result!r}"
        )

    state.current_response = result["response"]
    state.record_usage(result.get("usage"))

    console.print("[bold green]✓ Response received[/]\n")

    log_response(state.current_response)

    return state
