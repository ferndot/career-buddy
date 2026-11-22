"""Append-only JSON Lines event log. One event per line, tagged by `type`."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable
from pathlib import Path

from career_buddy.adapters.storage.file_lock import exclusive
from career_buddy.domain.events import (
    DuplicateDismissed,
    Event,
    FactDeleted,
    FactRevised,
    FactsImported,
    FactsMerged,
    LinkAdded,
    LinkRemoved,
    SourceRegistered,
    SourceRemoved,
)
from career_buddy.domain.model import Fact, FactBatch, FactKind, Link, LinkKind

log = logging.getLogger(__name__)


def _encode(event: Event) -> dict[str, object]:
    match event:
        case FactsImported(batch, source_key):
            return {**({"source_key": source_key} if source_key else {}),
                "type": "FactsImported",
                "facts": [
                    {"id": f.id, "kind": f.kind.value, "title": f.title, "attributes": f.attributes, "source": f.source}
                    for f in batch.facts
                ],
                "links": [{"source_id": l.source_id, "target_id": l.target_id, "kind": l.kind.value} for l in batch.links],
            }
        case FactRevised():
            return {"type": "FactRevised", "fact_id": event.fact_id, "title": event.title,
                    "attributes": event.attributes, "at": event.at}
        case FactsMerged():
            return {"type": "FactsMerged", "alias_id": event.alias_id, "canonical_id": event.canonical_id,
                    "at": event.at, "undo": event.undo, "auto": event.auto}
        case DuplicateDismissed():
            return {"type": "DuplicateDismissed", "a_id": event.a_id, "b_id": event.b_id, "at": event.at}
        case SourceRegistered():
            return {"type": "SourceRegistered", "source": event.source, "source_key": event.source_key, "at": event.at}
        case SourceRemoved():
            return {"type": "SourceRemoved", "source": event.source, "at": event.at}
        case FactDeleted():
            return {"type": "FactDeleted", "fact_id": event.fact_id, "at": event.at}
        case LinkAdded() | LinkRemoved():
            return {"type": type(event).__name__, "source_id": event.source_id, "target_id": event.target_id,
                    "kind": event.kind, "at": event.at}


def _decode(record: dict[str, object]) -> Event | None:
    match record["type"]:
        case "FactsImported":
            facts = tuple(
                Fact(f["id"], FactKind(f["kind"]), f["title"], f["attributes"], f["source"]) for f in record["facts"]
            )
            links = tuple(Link(l["source_id"], l["target_id"], LinkKind(l["kind"])) for l in record["links"])
            return FactsImported(FactBatch(facts, links), record.get("source_key", ""))
        case "FactRevised":
            return FactRevised(record["fact_id"], record["title"], record["attributes"], record["at"])
        case "FactsMerged":
            return FactsMerged(record["alias_id"], record["canonical_id"], record["undo"], record["at"], record["auto"])
        case "DuplicateDismissed":
            return DuplicateDismissed(record["a_id"], record["b_id"], record["at"])
        case "SourceRegistered":
            return SourceRegistered(record["source"], record["source_key"], record["at"])
        case "SourceRemoved":
            return SourceRemoved(record["source"], record["at"])
        case "FactDeleted":
            return FactDeleted(record["fact_id"], record["at"])
        case "LinkAdded" | "LinkRemoved":
            cls = LinkAdded if record["type"] == "LinkAdded" else LinkRemoved
            return cls(record["source_id"], record["target_id"], record["kind"], record["at"])
    log.warning("Skipping unknown event type %r", record["type"])
    return None


def split_complete(data: bytes) -> tuple[list[bytes], int]:
    """The finished lines at the start of `data` and the bytes they take. An unfinished last line stays out, and with it the bytes of a split multi-byte character."""
    end = data.rfind(b"\n") + 1
    return [line for line in data[:end].splitlines() if line.strip()], end


def _parse(line: bytes) -> Event | None:
    try:
        return _decode(json.loads(line))
    except (ValueError, KeyError, TypeError):  # a torn line (bad JSON or UTF-8, or missing fields); `append` ended it, so it is a whole line of garbage now
        log.warning("Skipping a line that is not JSON: %r", line[:80])
        return None


class JsonlEventLog:
    """One log per process. Appends are locked, so processes sharing the file never mix lines. `tail` returns what other processes appended."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = path.with_name(path.name + ".lock")
        self._offset = 0  # bytes before it were returned by `tail`, or are this process's own appends
        self._foreign: list[Event] = []  # events of other processes met while appending, for the next `tail`
        path.parent.mkdir(parents=True, exist_ok=True)

    def append(self, event: Event) -> None:
        line = (json.dumps(_encode(event), ensure_ascii=False) + "\n").encode("utf-8")
        with exclusive(self._lock):
            self._foreign += self._read_new()  # their lines come before ours in the file
            size = self._path.stat().st_size if self._path.exists() else 0
            data = (b"\n" if self._offset < size else b"") + line  # an unfinished line left by a dead writer is ended, so ours stays whole
            with self._path.open("ab") as handle:
                handle.write(data)
                handle.flush()
            self._offset = size + len(data)

    def replay(self) -> Iterable[Event]:
        """Every event in the file, from the start. It does not move the point `tail` continues from."""
        return self._read(0)[0]

    def tail(self) -> list[Event]:
        """The events other processes appended since the last `tail`; this process's own appends are never returned. A line still being written waits."""
        found, self._foreign = [*self._foreign, *self._read_new()], []
        return found

    def _read_new(self) -> list[Event]:
        events, used = self._read(self._offset)
        self._offset += used
        return events

    def _read(self, start: int) -> tuple[list[Event], int]:
        """The events from byte `start`, and the bytes used."""
        if not self._path.exists() or self._path.stat().st_size <= start:
            return [], 0
        with self._path.open("rb") as handle:
            handle.seek(start)
            lines, used = split_complete(handle.read())
        return [event for line in lines if (event := _parse(line)) is not None], used
