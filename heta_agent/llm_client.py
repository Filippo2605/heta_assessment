"""Thin wrapper around the Anthropic Messages API.

Isolated behind this class so orchestrator.py never touches the SDK directly -- swapping
models, adding retries/backoff, or switching providers happens only here.
"""
import os
import time
from pydantic import BaseModel, Field
from typing import Any, List, Dict
import anthropic
from dotenv import load_dotenv

load_dotenv()


# --------------------------------------------------------


MODEL = "claude-sonnet-4-5"  # TODO: confirm choice and justify it in the README
MAX_API_RETRIES = 3
RETRY_BACKOFF_SECONDS = 2.0


# --------------------------------------------------------


class Usage(BaseModel):
    input_tokens: int = 0
    output_tokens: int = 0


# --------------------------------------------------------


class LlmResponse(BaseModel):
    stop_reason: str
    content: List[Dict[str, Any]]  # Anthropic content blocks: {"type": "text"|"tool_use", ...}
    usage: Usage = Field(default_factory=Usage)


# --------------------------------------------------------


class ClaudeClient:
    """Sends one conversation turn to Claude and tracks cumulative token usage."""

    def __init__(self, api_key: str | None = None, model: str = MODEL) -> None:
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        if not self.api_key:
            raise RuntimeError("ANTHROPIC_API_KEY not set (env var or constructor arg)")
        self.model = model
        self.total_usage = Usage()
        self._client = anthropic.Anthropic(api_key=self.api_key)

    def call(
        self,
        system: str,
        messages: List[Dict[str, Any]],
        tools: List[Dict[str, Any]],
        max_tokens: int = 4096,
    ) -> LlmResponse:
        """Send one turn to Claude with tool definitions and return its response.

        Retries transient failures (rate limit / overloaded) with linear backoff; a bad
        request or auth error is not retried since retrying it would just fail again.
        """
        last_exc: Exception | None = None
        response = None
        for attempt in range(MAX_API_RETRIES):
            try:
                response = self._client.messages.create(
                    model=self.model,
                    max_tokens=max_tokens,
                    system=system,
                    messages=messages,
                    tools=tools,
                )
                break
            except (anthropic.RateLimitError, anthropic.InternalServerError) as exc:
                last_exc = exc
                time.sleep(RETRY_BACKOFF_SECONDS * (attempt + 1))
        if response is None:
            raise RuntimeError(f"Claude API failed after {MAX_API_RETRIES} attempts") from last_exc

        self.total_usage.input_tokens += response.usage.input_tokens
        self.total_usage.output_tokens += response.usage.output_tokens
        return LlmResponse(
            stop_reason=response.stop_reason,
            content=[block.model_dump() for block in response.content],
            usage=Usage(input_tokens=response.usage.input_tokens, output_tokens=response.usage.output_tokens),
        )


# --------------------------------------------------------
