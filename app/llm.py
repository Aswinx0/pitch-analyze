from __future__ import annotations

import json
import os
from typing import Any, Protocol


class LLMError(RuntimeError):
    """The model call failed or returned unusable output."""


class LLMNotConfigured(RuntimeError):
    """No API key found for any supported provider."""


class LLM(Protocol):
    def structured(self, *, system: str, user: str, tool_name: str, tool_description: str,
                   schema: dict[str, Any]) -> dict[str, Any]: ...


class GeminiLLM:
    """Google Gemini (free tier via Google AI Studio). Returns JSON that matches `schema`."""

    def __init__(self, api_key: str | None = None, model: str | None = None):
        from google import genai

        key = api_key or os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
        self._client = genai.Client(api_key=key)
        self._model = model or os.getenv("GEMINI_MODEL", "gemini-flash-latest")

    def structured(self, *, system, user, tool_name, tool_description, schema):
        from google.genai import types

        try:
            resp = self._client.models.generate_content(
                model=self._model,
                contents=user,
                config=types.GenerateContentConfig(
                    system_instruction=system,
                    temperature=0,
                    max_output_tokens=8192,
                    response_mime_type="application/json",
                    response_json_schema=schema,
                ),
            )
        except Exception as e:  # SDK raises several error types (quota, 400, network)
            raise LLMError(f"Gemini call failed: {e}") from e
        try:
            return json.loads(resp.text)
        except (TypeError, ValueError) as e:
            raise LLMError("Gemini returned no valid JSON.") from e


class AnthropicLLM:
    """Claude via the Anthropic API (paid). Forces a tool call so output matches `schema`."""

    def __init__(self, api_key: str | None = None, model: str | None = None):
        import anthropic

        self._client = anthropic.Anthropic(api_key=api_key or os.environ["ANTHROPIC_API_KEY"], max_retries=2)
        self._model = model or os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5")

    def structured(self, *, system, user, tool_name, tool_description, schema):
        import anthropic

        try:
            resp = self._client.messages.create(
                model=self._model,
                max_tokens=8192,
                system=system,
                tools=[{"name": tool_name, "description": tool_description, "input_schema": schema}],
                tool_choice={"type": "tool", "name": tool_name},
                messages=[{"role": "user", "content": user}],
            )
        except anthropic.APIError as e:
            raise LLMError(f"LLM call failed: {e}") from e
        for block in resp.content:
            if block.type == "tool_use" and block.name == tool_name:
                return block.input
        raise LLMError("Model returned no tool call.")


def provider_name() -> str | None:
    """Pick the provider from env: LLM_PROVIDER=gemini|anthropic, else whichever key is set (Gemini first)."""
    forced = os.getenv("LLM_PROVIDER", "").lower()
    if forced in ("gemini", "anthropic"):
        return forced
    if os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"):
        return "gemini"
    if os.getenv("ANTHROPIC_API_KEY"):
        return "anthropic"
    return None


def default_llm() -> LLM:
    name = provider_name()
    if name == "gemini":
        return GeminiLLM()
    if name == "anthropic":
        return AnthropicLLM()
    raise LLMNotConfigured("Set GOOGLE_API_KEY (free, Gemini) or ANTHROPIC_API_KEY.")
