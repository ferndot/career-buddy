"""Two processes append to one event log at the same time: every line stays whole, and no event is lost."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from career_buddy.adapters.storage.jsonl_event_log import JsonlEventLog
from career_buddy.domain.events import FactDeleted

APPENDS_PER_PROCESS = 150
PADDING = 20_000  # a long line is cut into several writes when nothing holds the others back
WRITER = (
    "import sys\n"
    "from pathlib import Path\n"
    "from career_buddy.adapters.storage.jsonl_event_log import JsonlEventLog\n"
    "from career_buddy.domain.events import FactDeleted\n"
    "log = JsonlEventLog(Path(sys.argv[1]))\n"
    "for i in range(int(sys.argv[3])):\n"
    "    log.append(FactDeleted(f'{sys.argv[2]}-{i}-' + 'x' * int(sys.argv[4]), 'now'))\n"
)


@pytest.fixture
def lines(tmp_path: Path) -> list[bytes]:
    """The lines of a log that two separate processes filled at the same time."""
    path = tmp_path / "events.jsonl"
    writers = [subprocess.Popen([sys.executable, "-c", WRITER, str(path), name, str(APPENDS_PER_PROCESS), str(PADDING)]) for name in ("a", "b")]
    assert [w.wait(timeout=240) for w in writers] == [0, 0]
    return path.read_bytes().splitlines()


def test_every_line_written_by_two_processes_is_valid_json(lines: list[bytes]) -> None:
    assert [json.loads(line)["type"] for line in lines] == ["FactDeleted"] * (2 * APPENDS_PER_PROCESS)


def test_no_event_of_either_process_is_lost(lines: list[bytes]) -> None:
    ids = {json.loads(line)["fact_id"].split("-x")[0] for line in lines}
    assert ids == {f"{name}-{i}" for name in ("a", "b") for i in range(APPENDS_PER_PROCESS)}


def test_the_lock_lives_in_its_own_file_beside_the_log(tmp_path: Path) -> None:
    JsonlEventLog(tmp_path / "events.jsonl").append(FactDeleted("a", "t"))
    assert (tmp_path / "events.jsonl.lock").exists()
