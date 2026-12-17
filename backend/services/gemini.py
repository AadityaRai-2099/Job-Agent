"""Thin Gemini wrapper. The parser depends only on the LLMClient protocol, so tests use a fake.

The response schema is embedded in the prompt (not passed as response_schema) because our Pydantic models use
extra="forbid", which the Gemini schema dialect may reject. We validate with Pydantic ourselves anyway.
"""
from __future__ import annotations

from typing import Protocol


class LLMError(Exception):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code  # "llm_error" | "llm_rate_limited"; messages never echo prompt content


class LLMClient(Protocol):
    def generate_json(self, system: str, user: str) -> str: ...


class GeminiClient:
    def __init__(self, api_key: str, model: str, timeout_s: int = 60):
        from google import genai  # imported lazily so the rest of the app works without the SDK configured
        from google.genai import types

        self._types = types
        self._model = model
        self._client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=timeout_s * 1000))

    def generate_json(self, system: str, user: str) -> str:
        try:
            resp = self._client.models.generate_content(
                model=self._model,
                contents=user,
                config=self._types.GenerateContentConfig(
                    system_instruction=system, response_mime_type="application/json", temperature=0),
            )
            return resp.text or ""
        except Exception as exc:  # noqa: BLE001
            text = str(exc)
            limited = "429" in text or "RESOURCE_EXHAUSTED" in text
            raise LLMError("llm_rate_limited" if limited else "llm_error") from None
