"""Write a text file whole or not at all."""

from __future__ import annotations

import os
import time
import uuid
from pathlib import Path

REPLACE_TRIES = 20


def write_text_atomically(path: Path, text: str) -> None:
    """A temp file in the same folder, then `os.replace`, so a reader never sees half a file."""
    temp = path.with_name(f"{uuid.uuid4().hex}.tmp")
    temp.write_text(text, encoding="utf-8")
    try:
        for attempt in range(REPLACE_TRIES):
            try:
                os.replace(temp, path)
                return
            except PermissionError:  # Windows refuses while a reader has the target open; it lets go in a moment
                if attempt == REPLACE_TRIES - 1:
                    raise
                time.sleep(0.01)
    finally:
        temp.unlink(missing_ok=True)  # nothing is left behind when the replace fails
