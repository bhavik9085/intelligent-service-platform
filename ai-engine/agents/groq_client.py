"""
Shared Groq API client (lazy).

Prefer ``agents.llm_client.complete_json_chat`` for agent calls — it routes
to Groq or Gemini based on MODEL_IN_USE.

This module remains for direct Groq access (e.g. smoke tests).
"""

import os
from typing import Any

from dotenv import load_dotenv

load_dotenv()

_groq_client: Any = None


def get_groq_client() -> Any:
    """Return a shared Groq client instance (initialised on first call)."""
    global _groq_client
    if _groq_client is None:
        from groq import Groq

        api_key: str = os.getenv("GROQ_API_KEY") or os.getenv("groq") or ""
        if not api_key:
            raise EnvironmentError(
                "Groq API key not found. "
                "Set GROQ_API_KEY or 'groq' in your environment or .env file."
            )
        _groq_client = Groq(api_key=api_key)
    return _groq_client
