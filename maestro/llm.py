"""Async LLM client with an Anthropic-primary / OpenAI-fallback factory.

The rest of the code depends only on the small ``LLMClient`` protocol below, so
tests can inject a fake client and run with NO API key.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Protocol, Type, TypeVar

from pydantic import BaseModel

from .config import (
    ANTHROPIC_MODEL,
    LLM_MAX_TOKENS,
    LLM_TEMPERATURE,
    OPENAI_MODEL,
    active_provider,
)

T = TypeVar("T", bound=BaseModel)


class MissingAPIKey(RuntimeError):
    pass


class LLMClient(Protocol):
    """Everything maestro needs from an LLM. Implement this to swap providers."""

    async def complete(self, system: str, user: str, *, temperature: float = ..., max_tokens: int = ...) -> str:
        ...


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0

    def add(self, i: int, o: int) -> None:
        self.input_tokens += int(i or 0)
        self.output_tokens += int(o or 0)
        self.calls += 1


USAGE = Usage()


# --- JSON helpers ------------------------------------------------------------
def extract_json(text: str) -> str:
    """Pull the first JSON object/array out of an LLM response.

    Tolerates code fences and surrounding prose, which models often add even when
    asked for raw JSON.
    """
    fenced = re.search(r"```(?:json)?\s*(.*?)```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1).strip()
    # Find the outermost {...} or [...] span.
    start = min(
        [i for i in (text.find("{"), text.find("[")) if i != -1],
        default=-1,
    )
    if start == -1:
        return text.strip()
    opening = text[start]
    closing = "}" if opening == "{" else "]"
    depth = 0
    for i in range(start, len(text)):
        if text[i] == opening:
            depth += 1
        elif text[i] == closing:
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    return text[start:].strip()


async def complete_model(client: LLMClient, system: str, user: str, schema: Type[T]) -> T:
    """Ask the LLM for JSON and validate it into a pydantic model."""
    instruction = (
        f"{system}\n\nRespond with ONLY valid JSON matching this schema:\n"
        f"{json.dumps(schema.model_json_schema())}"
    )
    raw = await client.complete(instruction, user, temperature=0.0)
    return schema.model_validate_json(extract_json(raw))


# --- Concrete providers ------------------------------------------------------
class AnthropicClient:
    def __init__(self, model: str = ANTHROPIC_MODEL):
        from anthropic import AsyncAnthropic

        self.model = model
        self._client = AsyncAnthropic()

    async def complete(self, system: str, user: str, *, temperature: float = LLM_TEMPERATURE, max_tokens: int = LLM_MAX_TOKENS) -> str:
        msg = await self._client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            temperature=temperature,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        USAGE.add(msg.usage.input_tokens, msg.usage.output_tokens)
        return "".join(block.text for block in msg.content if block.type == "text")


class OpenAIClient:
    def __init__(self, model: str = OPENAI_MODEL):
        from openai import AsyncOpenAI

        self.model = model
        self._client = AsyncOpenAI()

    async def complete(self, system: str, user: str, *, temperature: float = LLM_TEMPERATURE, max_tokens: int = LLM_MAX_TOKENS) -> str:
        resp = await self._client.chat.completions.create(
            model=self.model,
            temperature=temperature,
            max_tokens=max_tokens,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        if resp.usage:
            USAGE.add(resp.usage.prompt_tokens, resp.usage.completion_tokens)
        return resp.choices[0].message.content or ""


def get_llm() -> LLMClient:
    """Return a client for whichever provider has a key configured."""
    provider = active_provider()
    if provider == "anthropic":
        return AnthropicClient()
    if provider == "openai":
        return OpenAIClient()
    raise MissingAPIKey(
        "No LLM key found. Add ANTHROPIC_API_KEY (or OPENAI_API_KEY) to your .env file."
    )
