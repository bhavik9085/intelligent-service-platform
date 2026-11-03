"""
Context-Aware Weight Generation Agent system prompt.

The prompt text is stored alongside this file and loaded once at import time.
"""

import pathlib

_PROMPT_PATH = (
    pathlib.Path(__file__).resolve().parent
    / "context-aware_weight_generation_prompt.txt"
)


def _load_prompt() -> str:
    if not _PROMPT_PATH.exists():
        raise FileNotFoundError(
            f"Context-aware weight generation prompt file not found at: "
            f"{_PROMPT_PATH}"
        )
    return _PROMPT_PATH.read_text(encoding="utf-8")


CONTEXT_AWARE_WEIGHT_GENERATION_SYSTEM_PROMPT: str = _load_prompt()
