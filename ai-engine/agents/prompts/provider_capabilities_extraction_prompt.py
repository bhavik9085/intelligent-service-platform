"""
Provider Capabilities Extraction Agent system prompt.

The prompt text is stored alongside this file and loaded once at import time.
"""

import pathlib

_PROMPT_PATH = (
    pathlib.Path(__file__).resolve().parent
    / "provider_capabilities_extraction_prompt.txt"
)


def _load_prompt() -> str:
    if not _PROMPT_PATH.exists():
        raise FileNotFoundError(
            f"Provider capabilities prompt file not found at: {_PROMPT_PATH}"
        )
    return _PROMPT_PATH.read_text(encoding="utf-8")


PROVIDER_CAPABILITIES_SYSTEM_PROMPT: str = _load_prompt()
