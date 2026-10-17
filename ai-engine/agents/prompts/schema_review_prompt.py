"""
Schema Review Agent system prompt.

The prompt text is stored alongside this file in agents/prompts/ and is loaded
once at module import time.
"""

import pathlib

_PROMPT_PATH = (
    pathlib.Path(__file__).resolve()
    .parent                       # prompts/ directory
    / "schema_review_prompt.txt"
)


def _load_prompt() -> str:
    if not _PROMPT_PATH.exists():
        raise FileNotFoundError(
            f"Schema review prompt file not found at: {_PROMPT_PATH}"
        )
    return _PROMPT_PATH.read_text(encoding="utf-8")


# Loaded once at import time; raises immediately if the file is missing.
SCHEMA_REVIEW_SYSTEM_PROMPT: str = _load_prompt()
