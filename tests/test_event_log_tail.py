"""The event log lets a process read what another one appended: `tail` returns the events written since the last read, and never a line that is
still being written."""

import tempfile
from pathlib import Path

from hypothesis import given, settings, strategies as st

from career_buddy.adapters.storage.jsonl_event_log import JsonlEventLog, split_complete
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


def test_the_first_tail_returns_the_whole_log(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    written(path, FIRST, SECOND)
    assert JsonlEventLog(path).tail() == [FIRST, SECOND]


def test_replay_does_not_move_the_point_tail_continues_from(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    written(path, FIRST)
    reader = JsonlEventLog(path)
    assert list(reader.replay()) == list(reader.replay())
    assert reader.tail() == [FIRST]


def test_tail_returns_only_what_another_log_appended_since_its_last_call(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    reader, writer = JsonlEventLog(path), JsonlEventLog(path)
    writer.append(FIRST)
    assert reader.tail() == [FIRST]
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
    reader.tail()
    append_bytes(path, data[-5:])
    assert reader.tail() == [SECOND]


def tail_in_chunks(data: bytes, ends: list[int], target: Path) -> list[FactDeleted]:
    """What `tail` returns when `data` reaches the file in pieces that stop at each of `ends`."""
    reader, tailed, start = JsonlEventLog(target), [], 0
    for end in ends:
        append_bytes(target, data[start:end])
        tailed += reader.tail()
        start = end
    return tailed


@settings(max_examples=60, deadline=None)
@given(events=st.lists(EVENTS, min_size=1, max_size=6), cuts=st.lists(st.integers(min_value=0), max_size=8))
def test_tailing_in_any_chunks_gives_the_events_of_one_replay(events: list[FactDeleted], cuts: list[int]) -> None:
    with tempfile.TemporaryDirectory() as folder:
        data = written(Path(folder) / "source.jsonl", *events)
        ends = sorted({cut % (len(data) + 1) for cut in cuts} | {len(data)})
        assert tail_in_chunks(data, ends, Path(folder) / "target.jsonl") == list(JsonlEventLog(Path(folder) / "source.jsonl").replay())


def test_tail_does_not_return_an_event_this_log_appended_itself(tmp_path: Path) -> None:
    log = JsonlEventLog(tmp_path / "events.jsonl")
    log.append(FIRST)
    assert log.tail() == []


def test_tail_returns_what_another_log_appended_after_this_log_appended_its_own(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    mine, other = JsonlEventLog(path), JsonlEventLog(path)
    mine.append(FIRST)
    other.append(SECOND)
    assert mine.tail() == [SECOND]


def test_tail_returns_what_another_log_appended_before_this_log_appended_its_own(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    mine, other = JsonlEventLog(path), JsonlEventLog(path)
    other.append(FIRST)
    mine.append(SECOND)
    assert mine.tail() == [FIRST]


def test_tail_does_not_skip_an_event_appended_between_two_of_this_logs_own(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    mine, other = JsonlEventLog(path), JsonlEventLog(path)
    mine.append(FIRST)
    other.append(SECOND)
    mine.append(THIRD)
    assert mine.tail() == [SECOND]


def test_the_next_append_after_a_writer_died_mid_line_stays_whole(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    append_bytes(path, written(tmp_path / "source.jsonl", FIRST)[:-5])  # a torn line, as a crashed process leaves it
    JsonlEventLog(path).append(SECOND)
    assert list(JsonlEventLog(path).replay()) == [SECOND]


def play(steps: list[tuple[bool, FactDeleted]], mine: JsonlEventLog, other: JsonlEventLog) -> list[FactDeleted]:
    """Appends each event through this log or the other one; returns what the other one appended."""
    for own, event in steps:
        (mine if own else other).append(event)
    return [event for own, event in steps if not own]


@settings(max_examples=60, deadline=None)
@given(steps=st.lists(st.tuples(st.booleans(), EVENTS), max_size=8))
def test_the_tail_holds_exactly_the_events_other_logs_appended_in_file_order(steps: list[tuple[bool, FactDeleted]]) -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "events.jsonl"
        mine = JsonlEventLog(path)
        appended_by_others = play(steps, mine, JsonlEventLog(path))
        assert mine.tail() == appended_by_others


@settings(max_examples=100, deadline=None)
@given(data=st.binary(), cut=st.integers(min_value=0))
def test_a_stream_split_anywhere_gives_the_same_lines_as_the_whole(data: bytes, cut: int) -> None:
    first, used_first = split_complete(data[: cut % (len(data) + 1)])
    rest, used_rest = split_complete(data[used_first:])
    assert (first + rest, used_first + used_rest) == split_complete(data)


@given(data=st.binary())
def test_the_bytes_used_end_after_a_newline_or_are_none(data: bytes) -> None:
    used = split_complete(data)[1]
    assert data[:used].endswith(b"\n") or used == 0


def test_a_line_cut_inside_a_multi_byte_character_is_skipped_by_replay(tmp_path: Path) -> None:
    path = tmp_path / "events.jsonl"
    append_bytes(path, written(tmp_path / "source.jsonl", FactDeleted("é" * 20, "t"))[:-12])  # the writer died inside "é"
    JsonlEventLog(path).append(SECOND)
    assert list(JsonlEventLog(path).replay()) == [SECOND]


@settings(max_examples=60, deadline=None)
@given(torn=EVENTS, cut=st.integers(min_value=1, max_value=400))
def test_a_line_cut_anywhere_never_stops_the_next_append_from_being_read(torn: FactDeleted, cut: int) -> None:
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "events.jsonl"
        data = written(Path(folder) / "source.jsonl", torn)
        append_bytes(path, data[: min(cut, len(data) - 1)])
        JsonlEventLog(path).append(SECOND)
        assert list(JsonlEventLog(path).replay())[-1] == SECOND
