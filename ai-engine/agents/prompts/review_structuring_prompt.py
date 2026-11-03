"""
Review Structuring Agent system prompt.

The prompt text is stored alongside this file in agents/prompts/ and is loaded
once at module import time. Keeping the prompt in a separate text file makes it
easy to update without touching agent logic.
"""

import pathlib

_PROMPT_PATH = (
    pathlib.Path(__file__).resolve()
    .parent
    / "review_structuring_prompt.txt"
)


def _load_prompt() -> str:
    if not _PROMPT_PATH.exists():
        raise FileNotFoundError(
            f"Review structuring prompt file not found at: {_PROMPT_PATH}"
        )
    return _PROMPT_PATH.read_text(encoding="utf-8")


# Loaded once at import time; raises immediately if the file is missing.
REVIEW_STRUCTURING_SYSTEM_PROMPT: str = _load_prompt()
