"""Write full agent prompts and outputs to a local log file."""

from __future__ import annotations

import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
_LOG_FILE = _LOG_DIR / "agent_io.log"
_lock = threading.Lock()


def log_agent_call(
    agent_name: str,
    *,
    messages: list[dict[str, Any]],
    output: str,
    extra: str | None = None,
) -> Path:
    """
    Append one agent invocation (full prompt messages + raw output) to
    ``ai-engine/logs/agent_io.log``.
    """
    _LOG_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    parts = [
        "=" * 80,
        f"{stamp}  {agent_name}",
        "=" * 80,
    ]
    for index, message in enumerate(messages, start=1):
        role = message.get("role", "unknown")
        content = message.get("content", "")
        parts.append(f"----- message {index}  role={role} -----")
        parts.append(content if isinstance(content, str) else str(content))
        parts.append("")
    if extra:
        parts.append("----- extra -----")
        parts.append(extra)
        parts.append("")
    parts.append("----- output -----")
    parts.append(output if output else "<empty>")
    parts.append("")
    text = "\n".join(parts) + "\n"

    with _lock:
        with _LOG_FILE.open("a", encoding="utf-8") as handle:
            handle.write(text)

    logger.info("%s I/O written to %s", agent_name, _LOG_FILE)
    return _LOG_FILE
