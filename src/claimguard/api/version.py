"""Build and runtime identification for the /version endpoint."""

from __future__ import annotations

import os
import subprocess
from functools import lru_cache


@lru_cache(maxsize=1)
def commit_sha() -> str:
    """GIT_SHA, else RENDER_GIT_COMMIT, else ``git rev-parse HEAD``, else "unknown"."""

    for name in ("GIT_SHA", "RENDER_GIT_COMMIT"):
        value = os.getenv(name)
        if value:
            return value
    try:
        completed = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=2, check=True)
        return completed.stdout.strip() or "unknown"
    except (OSError, subprocess.SubprocessError):
        return "unknown"


def extractor_description() -> str:
    mode = os.getenv("EXTRACTION_MODE", "auto")
    model = os.getenv("LLM_MODEL")
    return f"{mode}:{model}" if model and mode != "regex" else mode
