"""The status file of a source job: written whole or not at all, and read with the lease in mind."""

import hashlib
import json
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from career_buddy.adapters.jobs.source_lease import SourceLeases
from career_buddy.adapters.jobs.status_file import JobStatus, StatusFiles, effective_state

STATES = ("running", "done", "failed")


def files(tmp_path: Path) -> StatusFiles:
    return StatusFiles(tmp_path, SourceLeases(tmp_path))


def test_a_written_status_reads_back(tmp_path: Path) -> None:
    files(tmp_path).write("cv.pdf", "Reading", 40, "done")
    assert files(tmp_path).read("cv.pdf") == JobStatus("Reading", 40, "done")


def test_a_step_without_measurable_progress_reads_back_as_none(tmp_path: Path) -> None:
    files(tmp_path).write("cv.pdf", "Asking the model", None, "done")
    assert files(tmp_path).read("cv.pdf").progress is None


def test_a_source_without_a_status_file_has_no_status(tmp_path: Path) -> None:
    assert files(tmp_path).read("cv.pdf") is None


def test_the_file_is_named_by_the_hash_of_the_source(tmp_path: Path) -> None:
    files(tmp_path / "jobs").write("cv.pdf", "Reading", 10, "running")
    path = tmp_path / "jobs" / f"{hashlib.sha256(b'cv.pdf').hexdigest()}.status.json"
    assert json.loads(path.read_text(encoding="utf-8")) == {"step": "Reading", "progress": 10, "state": "running"}


def test_a_shorter_status_replaces_a_longer_one_whole(tmp_path: Path) -> None:
    files(tmp_path).write("cv.pdf", "Reading a very long step name " * 20, 10, "running")
    files(tmp_path).write("cv.pdf", "Done", 100, "done")
    assert files(tmp_path).read("cv.pdf") == JobStatus("Done", 100, "done")


def test_writing_leaves_no_temporary_file_behind(tmp_path: Path) -> None:
    files(tmp_path).write("cv.pdf", "Reading", 10, "running")
    assert [p.name for p in tmp_path.iterdir()] == [f"{hashlib.sha256(b'cv.pdf').hexdigest()}.status.json"]


def test_running_with_the_lease_held_reads_as_running(tmp_path: Path) -> None:
    files(tmp_path).write("cv.pdf", "Reading", 10, "running")
    with SourceLeases(tmp_path).hold("cv.pdf"):
        assert files(tmp_path).read("cv.pdf").state == "running"


def test_running_with_the_lease_free_reads_as_interrupted(tmp_path: Path) -> None:
    files(tmp_path).write("cv.pdf", "Reading", 10, "running")
    assert files(tmp_path).read("cv.pdf").state == "interrupted"


def test_a_finished_job_is_not_interrupted(tmp_path: Path) -> None:
    files(tmp_path).write("cv.pdf", "Done", 100, "done")
    assert files(tmp_path).read("cv.pdf").state == "done"


@given(written=st.sampled_from(STATES), lease_held=st.booleans())
def test_only_a_running_job_without_a_lease_is_interrupted(written: str, lease_held: bool) -> None:
    assert (effective_state(written, lease_held) == "interrupted") == (written == "running" and not lease_held)


@given(written=st.sampled_from(STATES))
def test_a_held_lease_never_changes_the_state(written: str) -> None:
    assert effective_state(written, True) == written
