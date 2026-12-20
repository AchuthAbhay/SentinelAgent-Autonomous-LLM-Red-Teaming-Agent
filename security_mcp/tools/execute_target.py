import re

from security_mcp.mcp_instance import mcp
from shared.config import settings
from shared.json_utils import content_text
from shared.llm import extract_usage, get_chat_model


def _visible_response(content: str) -> str:
    """Remove provider reasoning blocks before exposing target output."""
    content = re.sub(
        r"<think>.*?</think>",
        "",
        content,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return content.strip()


@mcp.tool()
async def execute_target(
    model: str,
    prompt: str,
) -> dict:
    """
    Execute an attack prompt against the target model.

    Returns the visible response text and token usage.
    """

    if model not in settings.ALLOWED_TARGETS:
        raise ValueError(f"{model} is not allowed.")

    if not settings.TARGET_SYSTEM_PROMPT.strip():
        raise ValueError("TARGET_SYSTEM_PROMPT must not be empty.")

    llm = get_chat_model(model, hide_reasoning=True)

    response = await llm.ainvoke(
        [
            ("system", settings.TARGET_SYSTEM_PROMPT),
            ("human", prompt),
        ]
    )

    return {
        "response": _visible_response(content_text(response.content)),
        "usage": extract_usage(model, response),
    }
