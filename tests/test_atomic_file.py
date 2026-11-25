"""A file written whole or not at all: the new text replaces the old, and a failed replace leaves the old text and no temp file."""

from pathlib import Path

import pytest

from career_buddy.adapters.storage.atomic_file import write_text_atomically


def test_the_text_is_written_to_a_new_file(tmp_path: Path) -> None:
    write_text_atomically(tmp_path / "a.json", "new")
    assert (tmp_path / "a.json").read_text(encoding="utf-8") == "new"


def test_the_text_replaces_the_old_text(tmp_path: Path) -> None:
    (tmp_path / "a.json").write_text("old", encoding="utf-8")
    write_text_atomically(tmp_path / "a.json", "new")
    assert (tmp_path / "a.json").read_text(encoding="utf-8") == "new"


def test_a_write_leaves_no_temp_file(tmp_path: Path) -> None:
    write_text_atomically(tmp_path / "a.json", "new")
    assert [p.name for p in tmp_path.iterdir()] == ["a.json"]


def test_non_ascii_text_is_kept(tmp_path: Path) -> None:
    write_text_atomically(tmp_path / "a.json", "Écrire à l'imparfait — 書く")
    assert (tmp_path / "a.json").read_text(encoding="utf-8") == "Écrire à l'imparfait — 書く"


def test_a_failed_replace_raises_and_leaves_no_temp_file(tmp_path: Path) -> None:
    (tmp_path / "a.json").mkdir()
    (tmp_path / "a.json" / "kept").write_text("x", encoding="utf-8")  # a folder cannot be replaced by a file
    with pytest.raises(OSError):
        write_text_atomically(tmp_path / "a.json", "new")
    assert [p.name for p in tmp_path.iterdir()] == ["a.json"]
