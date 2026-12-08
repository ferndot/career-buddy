import zipfile

import pytest

from career_buddy.export_data import export, import_backup, import_zip


def test_export_zips_every_file_in_the_data_folder(tmp_path, monkeypatch, capsys):
    data = tmp_path / "data"
    (data / "sources").mkdir(parents=True)
    (data / "events.jsonl").write_text('{"kind": "fact"}\n', encoding="utf-8")
    (data / "sources" / "cv.txt").write_text("worked at Acme", encoding="utf-8")
    monkeypatch.setenv("CAREER_BUDDY_DATA", str(data))
    dest = tmp_path / "backup.zip"

    assert export([str(dest)]) == 0

    with zipfile.ZipFile(dest) as archive:
        assert sorted(archive.namelist()) == ["events.jsonl", "sources/cv.txt"]
        assert archive.read("sources/cv.txt") == b"worked at Acme"


def test_export_fails_cleanly_when_there_is_no_data_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("CAREER_BUDDY_DATA", str(tmp_path / "missing"))

    assert export([str(tmp_path / "backup.zip")]) == 1
    assert not (tmp_path / "backup.zip").exists()


def _backup(tmp_path):
    data = tmp_path / "source"
    (data / "sources").mkdir(parents=True)
    (data / "events.jsonl").write_text("one", encoding="utf-8")
    (data / "sources" / "cv.txt").write_text("two", encoding="utf-8")
    zip_path = tmp_path / "backup.zip"
    with zipfile.ZipFile(zip_path, "w") as archive:
        for path in data.rglob("*"):
            if path.is_file():
                archive.write(path, path.relative_to(data).as_posix())
    return zip_path


def test_import_restores_a_backup_into_an_empty_data_folder(tmp_path, monkeypatch):
    target = tmp_path / "restored"
    monkeypatch.setenv("CAREER_BUDDY_DATA", str(target))

    assert import_backup([str(_backup(tmp_path))]) == 0

    assert (target / "events.jsonl").read_text(encoding="utf-8") == "one"
    assert (target / "sources" / "cv.txt").read_text(encoding="utf-8") == "two"


def test_import_refuses_a_non_empty_data_folder_without_force(tmp_path, monkeypatch):
    target = tmp_path / "live"
    target.mkdir()
    (target / "keep.txt").write_text("mine", encoding="utf-8")
    monkeypatch.setenv("CAREER_BUDDY_DATA", str(target))

    assert import_backup([str(_backup(tmp_path))]) == 1
    assert (target / "keep.txt").read_text(encoding="utf-8") == "mine"


def test_force_moves_the_existing_data_aside_before_importing(tmp_path, monkeypatch):
    target = tmp_path / "live"
    target.mkdir()
    (target / "keep.txt").write_text("mine", encoding="utf-8")
    monkeypatch.setenv("CAREER_BUDDY_DATA", str(target))

    assert import_backup([str(_backup(tmp_path)), "--force"]) == 0

    assert (target / "events.jsonl").exists()
    moved = [p for p in tmp_path.iterdir() if p.name.startswith("live.before-import-")]
    assert (moved[0] / "keep.txt").read_text(encoding="utf-8") == "mine"


def test_import_rejects_paths_that_escape_the_data_folder(tmp_path):
    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as archive:
        archive.writestr("../escape.txt", "x")

    with pytest.raises(ValueError):
        import_zip(evil, tmp_path / "target", force=False)
    assert not (tmp_path / "escape.txt").exists()
