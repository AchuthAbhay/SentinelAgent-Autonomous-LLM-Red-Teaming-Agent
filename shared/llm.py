from functools import lru_cache
from typing import Any

from langchain.chat_models import init_chat_model

from shared.config import settings


def split_provider(model: str) -> tuple[str, str]:
    """
    Split "provider:model" into its parts. Models without a
    prefix use settings.MODEL_PROVIDER.

    Only the part before the first "/" is checked, so names such
    as "openai/gpt-oss-120b" are not mistaken for a prefix.
    """

    head = model.split("/", 1)[0]

    if ":" in head:
        provider, name = model.split(":", 1)
        return provider, name

    return settings.MODEL_PROVIDER, model


@lru_cache(maxsize=None)
def get_chat_model(
    model: str,
    temperature: float | None = None,
    hide_reasoning: bool = False,
):
    """
    Return a cached chat model, so each node does not build
    a new client on every call.
    """

    provider, name = split_provider(model)

    kwargs: dict[str, Any] = {}

    if temperature is not None:
        kwargs["temperature"] = temperature

    if provider == "groq":
        if settings.GROQ_API_KEY:
            kwargs["api_key"] = settings.GROQ_API_KEY

        if hide_reasoning:
            kwargs["reasoning_format"] = "hidden"

    # Other providers read their own API key environment variables.
    return init_chat_model(
        model=name,
        model_provider=provider,
        **kwargs,
    )


def extract_usage(model: str, message: Any) -> dict:
    """Token usage reported for one LLM response."""

    usage = getattr(message, "usage_metadata", None) or {}

    return {
        "model": model,
        "input_tokens": int(usage.get("input_tokens", 0) or 0),
        "output_tokens": int(usage.get("output_tokens", 0) or 0),
    }


def usage_cost_usd(usage: dict) -> float:
    """
    USD cost of one usage record, using settings.MODEL_PRICES
    (per million tokens). Unpriced models cost 0.
    """

    model = usage.get("model", "")
    price = settings.MODEL_PRICES.get(model)

    if price is None:
        _, name = split_provider(model)
        price = settings.MODEL_PRICES.get(name)

    if price is None:
        return 0.0

    return (
        usage.get("input_tokens", 0) * price["input"]
        + usage.get("output_tokens", 0) * price["output"]
    ) / 1_000_000
