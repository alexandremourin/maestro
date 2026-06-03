"""Web search backends.

DuckDuckGo is the default and needs NO API key. Tavily and Exa are optional and
used only when their key is set. All backends return a uniform list[Source] and
fail soft (return []) so one bad search never crashes a worker.
"""
from __future__ import annotations

import asyncio
import json
import os
import urllib.request
from typing import Protocol

from .config import SEARCH_BACKEND, SEARCH_RESULTS_PER_QUERY
from .schemas import Source


class SearchBackend(Protocol):
    async def search(self, query: str, max_results: int = ...) -> list[Source]:
        ...


class DuckDuckGoBackend:
    """Keyless web search via the duckduckgo (ddgs) library."""

    async def search(self, query: str, max_results: int = SEARCH_RESULTS_PER_QUERY) -> list[Source]:
        def _run() -> list[Source]:
            try:
                try:
                    from ddgs import DDGS
                except ImportError:  # older package name
                    from duckduckgo_search import DDGS  # type: ignore
                out: list[Source] = []
                with DDGS() as ddgs:
                    for r in ddgs.text(query, max_results=max_results):
                        out.append(
                            Source(
                                title=r.get("title", ""),
                                url=r.get("href") or r.get("url", ""),
                                snippet=r.get("body") or r.get("snippet", ""),
                            )
                        )
                return out
            except Exception:
                return []

        # ddgs is synchronous; run it off the event loop so workers stay parallel.
        return await asyncio.to_thread(_run)


class _HttpJSONBackend:
    """Shared helper for REST search APIs (Tavily, Exa) via stdlib urllib."""

    endpoint = ""
    api_key_env = ""

    def _payload(self, query: str, max_results: int) -> dict:  # pragma: no cover - overridden
        raise NotImplementedError

    def _parse(self, data: dict) -> list[Source]:  # pragma: no cover - overridden
        raise NotImplementedError

    async def search(self, query: str, max_results: int = SEARCH_RESULTS_PER_QUERY) -> list[Source]:
        def _run() -> list[Source]:
            key = os.getenv(self.api_key_env)
            if not key:
                return []
            try:
                body = json.dumps(self._payload(query, max_results)).encode()
                req = urllib.request.Request(
                    self.endpoint,
                    data=body,
                    headers={"Content-Type": "application/json", "x-api-key": key},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=20) as resp:
                    return self._parse(json.loads(resp.read()))
            except Exception:
                return []

        return await asyncio.to_thread(_run)


class TavilyBackend(_HttpJSONBackend):
    endpoint = "https://api.tavily.com/search"
    api_key_env = "TAVILY_API_KEY"

    def _payload(self, query: str, max_results: int) -> dict:
        return {"query": query, "max_results": max_results, "api_key": os.getenv(self.api_key_env)}

    def _parse(self, data: dict) -> list[Source]:
        return [
            Source(title=r.get("title", ""), url=r.get("url", ""), snippet=r.get("content", ""))
            for r in data.get("results", [])
        ]


class ExaBackend(_HttpJSONBackend):
    endpoint = "https://api.exa.ai/search"
    api_key_env = "EXA_API_KEY"

    def _payload(self, query: str, max_results: int) -> dict:
        return {"query": query, "numResults": max_results, "contents": {"text": True}}

    def _parse(self, data: dict) -> list[Source]:
        return [
            Source(
                title=r.get("title", ""),
                url=r.get("url", ""),
                snippet=(r.get("text", "") or "")[:500],
            )
            for r in data.get("results", [])
        ]


_BACKENDS = {
    "duckduckgo": DuckDuckGoBackend,
    "tavily": TavilyBackend,
    "exa": ExaBackend,
}


def get_search_backend(name: str | None = None) -> SearchBackend:
    """Return the configured backend, defaulting to keyless DuckDuckGo."""
    name = (name or SEARCH_BACKEND).lower()
    return _BACKENDS.get(name, DuckDuckGoBackend)()
