"""`career-buddy export`: zip the whole data folder into one backup file."""

from __future__ import annotations

import os
import sys
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath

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


def import_zip(archive_path: Path, target: Path, force: bool) -> int:
    """Restore a backup into `target`; return how many files were written.

    Refuses a non-empty target unless `force`, which moves the old folder aside first.
    """
    with zipfile.ZipFile(archive_path) as archive:
        names = archive.namelist()
        for name in names:
            parts = PurePosixPath(name).parts
            if PurePosixPath(name).is_absolute() or ".." in parts or ":" in name:
                raise ValueError(f"unsafe path in backup: {name}")
        if target.is_dir() and any(target.iterdir()):
            if not force:
                raise FileExistsError(f"{target} already has data; pass --force to move it aside and import")
            aside = target.with_name(f"{target.name}.before-import-{datetime.now():%Y%m%d-%H%M%S}")
            target.rename(aside)
        target.mkdir(parents=True, exist_ok=True)
        archive.extractall(target)
    return len(names)


def import_backup(argv: list[str]) -> int:
    force = "--force" in argv
    paths = [arg for arg in argv if arg != "--force"]
    if len(paths) != 1:
        print("Usage: career-buddy import <backup.zip> [--force]", file=sys.stderr)
        return 2
    try:
        count = import_zip(Path(paths[0]), data_dir(), force)
    except (FileExistsError, ValueError, zipfile.BadZipFile, FileNotFoundError) as error:
        print(f"Import failed: {error}", file=sys.stderr)
        return 1
    print(f"Imported {count} files into {data_dir()}")
    return 0


def export(argv: list[str]) -> int:
    source = data_dir()
    if not source.is_dir():
        print(f"No data folder at {source}; nothing to export.", file=sys.stderr)
        return 1
    dest = Path(argv[0]) if argv else Path(f"career-buddy-backup-{datetime.now():%Y%m%d-%H%M%S}.zip")
    count = export_zip(source, dest)
    print(f"Exported {count} files from {source} to {dest.resolve()}")
    return 0
