"""
Review Aspect Approval Agent system prompt.

The prompt text is stored alongside this file and loaded once at import time.
"""

import pathlib

_PROMPT_PATH = (
    pathlib.Path(__file__).resolve().parent / "review_aspects_approval_prompt.txt"
)


def _load_prompt() -> str:
    if not _PROMPT_PATH.exists():
        raise FileNotFoundError(
            f"Review aspects approval prompt file not found at: {_PROMPT_PATH}"
        )
    return _PROMPT_PATH.read_text(encoding="utf-8")


REVIEW_ASPECTS_APPROVAL_SYSTEM_PROMPT: str = _load_prompt()
