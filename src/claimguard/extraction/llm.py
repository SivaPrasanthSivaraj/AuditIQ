"""LLM provider interface and the committed response cache.

The LLM is used for two things only: extracting bill fields and writing synthetic
bill text. It never decides a claim; decisions come from ``policy_engine``.

Every response is cached under ``data/llm_cache/<sha256>.json`` where the key is
``sha256(model | prompt_version | text)``. The cache is committed, so the
evaluation re-runs with ``LLM_PROVIDER=none`` and no API key.

Environment:
    LLM_PROVIDER   none | gemini           (default none)
    LLM_API_KEY    provider key            (never committed)
    LLM_MODEL      model name              (default DEFAULT_MODEL)
    LLM_CACHE_DIR  cache directory         (default <repo>/data/llm_cache)
    LLM_MIN_INTERVAL  seconds between live calls (default 4, free-tier friendly)
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path
from typing import Protocol

DEFAULT_MODEL = "gemini-3.5-flash-lite"
REPO_ROOT = Path(__file__).resolve().parents[3]


class LLMUnavailable(RuntimeError):
    """No provider is configured and the response is not cached."""


class LLMError(RuntimeError):
    """The provider failed or returned something that is not valid JSON."""


class LLMClient(Protocol):
    model: str

    def complete_json(self, prompt: str, schema: object | None = None, *, system: str | None = None) -> dict: ...


class NullClient:
    """Offline client: any live call fails explicitly (never a silent default)."""

    def __init__(self, model: str | None = None):
        self.model = model or os.getenv("LLM_MODEL") or DEFAULT_MODEL

    def complete_json(self, prompt: str, schema: object | None = None, *, system: str | None = None) -> dict:
        raise LLMUnavailable("LLM_PROVIDER=none and the response is not in the cache")


class GeminiClient:
    """Gemini via ``google-genai``. Temperature 0, JSON mode, bounded retries."""

    def __init__(self, api_key: str, model: str | None = None, min_interval: float | None = None):
        from google import genai  # imported lazily so offline use needs no network stack

        self.model = model or os.getenv("LLM_MODEL") or DEFAULT_MODEL
        self._client = genai.Client(api_key=api_key)
        self._min_interval = float(os.getenv("LLM_MIN_INTERVAL", "4")) if min_interval is None else min_interval
        self._last_call = 0.0

    def complete_json(self, prompt: str, schema: object | None = None, *, system: str | None = None) -> dict:
        from google.genai import types

        # Structured output is requested through JSON mime mode; the caller validates the shape
        # (pydantic + grounding) so no provider-specific schema dialect is relied on.
        config = types.GenerateContentConfig(
            temperature=0,
            response_mime_type="application/json",
            system_instruction=system,
            **({"response_json_schema": schema} if isinstance(schema, dict) else {}),
        )
        last_error: Exception | None = None
        for attempt in range(4):
            wait = self._min_interval - (time.monotonic() - self._last_call)
            if wait > 0:
                time.sleep(wait)
            try:
                self._last_call = time.monotonic()
                response = self._client.models.generate_content(model=self.model, contents=prompt, config=config)
                text = response.text or ""
                return json.loads(text)
            except json.JSONDecodeError as exc:
                raise LLMError(f"model returned invalid JSON: {exc}") from exc
            except Exception as exc:  # network, quota, 5xx: back off and retry a few times
                last_error = exc
                time.sleep(2 ** (attempt + 1))
        raise LLMError(f"LLM call failed after retries: {last_error}")


def configured_model() -> str:
    return os.getenv("LLM_MODEL") or DEFAULT_MODEL


def client_from_env() -> LLMClient:
    provider = (os.getenv("LLM_PROVIDER") or "none").strip().lower()
    if provider == "none":
        return NullClient()
    if provider == "gemini":
        key = os.getenv("LLM_API_KEY")
        if not key:
            raise LLMUnavailable("LLM_PROVIDER=gemini requires LLM_API_KEY")
        return GeminiClient(key)
    raise ValueError(f"unsupported LLM_PROVIDER: {provider!r}")


def cache_dir() -> Path:
    return Path(os.getenv("LLM_CACHE_DIR") or REPO_ROOT / "data" / "llm_cache")


def cache_key(model: str, prompt_version: str, text: str) -> str:
    return hashlib.sha256(f"{model}|{prompt_version}|{text}".encode()).hexdigest()


def cache_get(key: str, directory: Path | None = None) -> dict | None:
    path = (directory or cache_dir()) / f"{key}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))["response"]


def cache_put(key: str, model: str, prompt_version: str, response: dict, directory: Path | None = None) -> None:
    target = directory or cache_dir()
    target.mkdir(parents=True, exist_ok=True)
    payload = {"model": model, "prompt_version": prompt_version, "response": response}
    (target / f"{key}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")


def cached_complete_json(
    client: LLMClient,
    *,
    prompt_version: str,
    text: str,
    prompt: str,
    schema: object | None = None,
    system: str | None = None,
    directory: Path | None = None,
) -> tuple[dict, bool]:
    """Return ``(response, from_cache)``. A cache miss calls the client (which may raise)."""

    key = cache_key(client.model, prompt_version, text)
    hit = cache_get(key, directory)
    if hit is not None:
        return hit, True
    response = client.complete_json(prompt, schema, system=system)
    cache_put(key, client.model, prompt_version, response, directory)
    return response, False


def is_cached(model: str, prompt_version: str, text: str, directory: Path | None = None) -> bool:
    return cache_get(cache_key(model, prompt_version, text), directory) is not None
