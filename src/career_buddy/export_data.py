"""`career-buddy export`: zip the whole data folder into one backup file."""

from __future__ import annotations

import os
import sys
import zipfile
from datetime import datetime
from pathlib import Path

from career_buddy.paths import default_data_dir


def data_dir() -> Path:
    return Path(os.environ.get("CAREER_BUDDY_DATA") or default_data_dir())


def export_zip(source: Path, dest: Path) -> int:
    """Write every file under `source` into `dest`; return how many files were written."""
    count = 0
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(source.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(source).as_posix())
                count += 1
    return count


def export(argv: list[str]) -> int:
    source = data_dir()
    if not source.is_dir():
        print(f"No data folder at {source}; nothing to export.", file=sys.stderr)
        return 1
    dest = Path(argv[0]) if argv else Path(f"career-buddy-backup-{datetime.now():%Y%m%d-%H%M%S}.zip")
    count = export_zip(source, dest)
    print(f"Exported {count} files from {source} to {dest.resolve()}")
    return 0
