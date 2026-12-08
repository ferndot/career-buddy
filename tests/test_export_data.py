import zipfile

from career_buddy.export_data import export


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
