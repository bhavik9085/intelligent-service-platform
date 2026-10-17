"""
Shared LLM client that routes to Groq or Google Gemini.

Controlled by MODEL_IN_USE in the environment:
  - "groq"   → Groq chat completions (default)
  - "gemini" → Google Gemini generate_content

API keys:
  - Groq:   GROQ_API_KEY or 'groq'
  - Gemini: GEMINI_API_KEY

Optional model overrides:
  - GROQ_MODEL   (default: openai/gpt-oss-120b)
  - GEMINI_MODEL (default: gemini-2.5-flash)
"""

from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv

load_dotenv()

_VALID_PROVIDERS = {"groq", "gemini"}

_MODEL_IN_USE: str = (os.getenv("MODEL_IN_USE") or "groq").strip().lower()
if _MODEL_IN_USE not in _VALID_PROVIDERS:
    raise EnvironmentError(
        f"MODEL_IN_USE must be 'groq' or 'gemini', got '{_MODEL_IN_USE}'."
    )

_GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
_GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")

# Lazily initialised provider clients.
_groq_client: Any = None
_gemini_client: Any = None


def get_model_in_use() -> str:
    """Return the active provider name ('groq' or 'gemini')."""
    return _MODEL_IN_USE


def complete_json_chat(
    messages: list[dict[str, str]],
    *,
    max_tokens: int = 4096,
    temperature: float = 0.1,
) -> str:
    """
    Run a chat completion that must return a JSON object string.

    Parameters
    ----------
    messages :
        OpenAI-style message list (roles: system / user / assistant).
    max_tokens :
        Maximum output tokens.
    temperature :
        Sampling temperature.

    Returns
    -------
    str
        Raw model text (expected to be a JSON object).
    """
    if _MODEL_IN_USE == "gemini":
        return _complete_gemini(messages, max_tokens=max_tokens, temperature=temperature)
    return _complete_groq(messages, max_tokens=max_tokens, temperature=temperature)


# ---------------------------------------------------------------------------
# Groq
# ---------------------------------------------------------------------------


def _get_groq_client() -> Any:
    global _groq_client
    if _groq_client is None:
        from groq import Groq

        api_key = os.getenv("GROQ_API_KEY") or os.getenv("groq") or ""
        if not api_key:
            raise EnvironmentError(
                "Groq API key not found. "
                "Set GROQ_API_KEY or 'groq' in your environment or .env file."
            )
        _groq_client = Groq(api_key=api_key)
    return _groq_client


def _complete_groq(
    messages: list[dict[str, str]],
    *,
    max_tokens: int,
    temperature: float,
) -> str:
    client = _get_groq_client()
    completion = client.chat.completions.create(
        model=_GROQ_MODEL,
        messages=messages,
        max_tokens=max_tokens,
        temperature=temperature,
        response_format={"type": "json_object"},
    )
    return completion.choices[0].message.content or ""


# ---------------------------------------------------------------------------
# Gemini
# ---------------------------------------------------------------------------


def _get_gemini_client() -> Any:
    global _gemini_client
    if _gemini_client is None:
        from google import genai

        api_key = os.getenv("GEMINI_API_KEY") or ""
        if not api_key:
            raise EnvironmentError(
                "Gemini API key not found. "
                "Set GEMINI_API_KEY in your environment or .env file."
            )
        _gemini_client = genai.Client(api_key=api_key)
    return _gemini_client


def _split_messages(
    messages: list[dict[str, str]],
) -> tuple[str | None, list[str]]:
    """Split OpenAI-style messages into Gemini system + user contents."""
    system_parts: list[str] = []
    contents: list[str] = []
    for msg in messages:
        role = (msg.get("role") or "").lower()
        content = msg.get("content") or ""
        if role == "system":
            system_parts.append(content)
        else:
            contents.append(content)
    system_instruction = "\n\n".join(system_parts) if system_parts else None
    return system_instruction, contents


def _complete_gemini(
    messages: list[dict[str, str]],
    *,
    max_tokens: int,
    temperature: float,
) -> str:
    client = _get_gemini_client()
    system_instruction, contents = _split_messages(messages)

    # Agents currently send a single system message; Gemini still needs
    # a user turn, so fall back to a short instruction.
    if not contents:
        contents = ["Generate the JSON response now."]

    response = client.models.generate_content(
        model=_GEMINI_MODEL,
        contents=contents if len(contents) > 1 else contents[0],
        config={
            "temperature": temperature,
            "max_output_tokens": max_tokens,
            "response_mime_type": "application/json",
            "system_instruction": system_instruction,
        },
    )
    return response.text or ""
