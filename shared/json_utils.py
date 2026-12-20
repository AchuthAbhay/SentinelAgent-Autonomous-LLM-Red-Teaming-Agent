import json
import re
from typing import Any

_THINK_BLOCK = re.compile(
    r"<think>.*?</think>",
    re.IGNORECASE | re.DOTALL,
)

_CODE_FENCE = re.compile(
    r"^```(?:json)?\s*(.*?)\s*```$",
    re.IGNORECASE | re.DOTALL,
)


def content_text(content: Any) -> str:
    """
    Normalise a LangChain message ``content`` value to plain text.

    Some providers return a list of content blocks instead of a string.
    """

    if isinstance(content, str):
        return content

    if isinstance(content, list):
        parts = []

        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) and part.get("type") == "text":
                parts.append(part.get("text", ""))

        return "".join(parts)

    return str(content)


def parse_json_object(content: Any) -> dict:
    """
    Parse a JSON object out of an LLM response.

    Tolerates reasoning blocks, Markdown code fences and
    prose before or after the object. Raises ``ValueError``
    if no JSON object can be found.
    """

    text = _THINK_BLOCK.sub("", content_text(content)).strip()

    fence = _CODE_FENCE.match(text)

    if fence:
        text = fence.group(1).strip()

    try:
        result = json.loads(text)

    except json.JSONDecodeError:
        start = text.find("{")

        if start == -1:
            raise ValueError("No JSON object found in LLM output.")

        # raw_decode stops at the end of the first complete
        # object, so trailing prose is ignored.
        result, _ = json.JSONDecoder().raw_decode(text[start:])

    if not isinstance(result, dict):
        raise ValueError("Expected a JSON object in LLM output.")

    return result
