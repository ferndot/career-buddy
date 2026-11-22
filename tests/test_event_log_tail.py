"""The event log lets a process read what another one appended: `tail` returns the events written since the last read, and never a line that is
still being written."""

import tempfile
from pathlib import Path

from hypothesis import given, settings, strategies as st

from career_buddy.adapters.storage.jsonl_event_log import JsonlEventLog
from career_buddy.domain.events import FactDeleted

FIRST, SECOND, THIRD = FactDeleted("a", "t1"), FactDeleted("b", "t2"), FactDeleted("c", "t3")
EVENTS = st.builds(FactDeleted, st.text(min_size=1), st.text(max_size=5))  # any text, so a cut can fall inside a multi-byte character


def written(path: Path, *events: FactDeleted) -> bytes:
    """The bytes the log writes for these events."""
    log = JsonlEventLog(path)
    for event in events:
        log.append(event)
    return path.read_bytes()


def append_bytes(path: Path, data: bytes) -> None:
    with path.open("ab") as handle:
        handle.write(data)


def test_tail_is_empty_before_the_file_exists(tmp_path: Path) -> None:
    assert JsonlEventLog(tmp_path / "events.jsonl").tail() == []


def test_tail_returns_only_what_another_log_appended_after_the_replay(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    reader, writer = JsonlEventLog(path), JsonlEventLog(path)
    writer.append(FIRST)
    assert list(reader.replay()) == [FIRST]
    writer.append(SECOND)
    assert reader.tail() == [SECOND]


def test_tail_returns_an_event_only_once(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    reader, writer = JsonlEventLog(path), JsonlEventLog(path)
    writer.append(FIRST)
    reader.tail()
    assert reader.tail() == []


def test_replay_ignores_a_last_line_that_is_not_finished(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    data = written(tmp_path / "source.jsonl", FIRST, SECOND)
    append_bytes(path, data[:-5])  # the second line without its end
    assert list(JsonlEventLog(path).replay()) == [FIRST]


def test_tail_returns_the_unfinished_line_once_it_is_complete(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    data = written(tmp_path / "source.jsonl", FIRST, SECOND)
    append_bytes(path, data[:-5])
    reader = JsonlEventLog(path)
    reader.replay()
    append_bytes(path, data[-5:])
    assert reader.tail() == [SECOND]


@settings(max_examples=60, deadline=None)
@given(events=st.lists(EVENTS, min_size=1, max_size=6), cuts=st.lists(st.integers(min_value=0), max_size=8))
def test_tailing_in_any_chunks_gives_the_events_of_one_replay(events: list[FactDeleted], cuts: list[int]) -> None:
    with tempfile.TemporaryDirectory() as folder:
        data = written(Path(folder) / "source.jsonl", *events)
        ends = sorted({cut % (len(data) + 1) for cut in cuts} | {len(data)})
        target = Path(folder) / "target.jsonl"
        reader, tailed, start = JsonlEventLog(target), [], 0
        for end in ends:
            append_bytes(target, data[start:end])
            tailed += reader.tail()
            start = end
        assert tailed == list(JsonlEventLog(Path(folder) / "source.jsonl").replay())
