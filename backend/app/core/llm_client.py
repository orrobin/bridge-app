import logging
from typing import TypeVar

import anthropic
from pydantic import BaseModel

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

# A user waits on the response, so keep each call bounded; the SDK retries
# transient failures (429/5xx/timeouts) itself.
_REQUEST_TIMEOUT_SECONDS = 60.0
_MAX_RETRIES = 2


class LLMError(RuntimeError):
    """A Claude call that produced no usable output (API error, refusal, truncation).

    Callers catch this and fall back to the deterministic heuristic provider, so a
    model outage degrades answer quality instead of failing the user's request.
    """


class LLMClient:
    """Thin wrapper over the official Anthropic SDK that returns schema-validated output."""

    def __init__(self, api_key: str, model: str) -> None:
        self._client = anthropic.Anthropic(
            api_key=api_key, timeout=_REQUEST_TIMEOUT_SECONDS, max_retries=_MAX_RETRIES
        )
        self._model = model

    def parse(self, system: str, user: str, output_model: type[T], max_tokens: int = 4000) -> T:
        """One request whose response is constrained to and validated against `output_model`
        (structured outputs), so there's no hand-rolled JSON parsing to break."""
        try:
            response = self._client.messages.parse(
                model=self._model,
                max_tokens=max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_format=output_model,
            )
        except anthropic.APIError as exc:
            raise LLMError(f"Claude request failed: {type(exc).__name__}") from exc

        if response.stop_reason == "refusal":
            details = getattr(response, "stop_details", None)
            category = getattr(details, "category", None)
            raise LLMError(f"Claude declined the request (category: {category})")
        if response.stop_reason == "max_tokens":
            raise LLMError("Claude response was cut off at max_tokens")
        if response.parsed_output is None:
            raise LLMError("Claude response did not match the expected schema")
        return response.parsed_output
