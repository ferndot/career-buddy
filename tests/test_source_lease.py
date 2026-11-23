"""One job per source across processes: an OS file lock per source, free again when its holder ends or dies."""

import hashlib
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from career_buddy.adapters.jobs.source_lease import SourceLeases
from career_buddy.application.ports import SourceBusy

HOLDER = (
    "import sys, time\n"
    "from pathlib import Path\n"
    "from career_buddy.adapters.jobs.source_lease import SourceLeases\n"
    "with SourceLeases(Path(sys.argv[1])).hold(sys.argv[2]):\n"
    "    print('held', flush=True)\n"
    "    time.sleep(120)\n"
)


def held_after_death(leases: SourceLeases, source: str) -> bool:
    """The OS drops a dead process's locks a moment after the process ends, so give it up to ten seconds."""
    deadline = time.monotonic() + 10
    while leases.held(source) and time.monotonic() < deadline:
        time.sleep(0.05)
    return leases.held(source)


def test_a_held_source_is_busy_for_a_second_taker(tmp_path: Path) -> None:
    with SourceLeases(tmp_path).hold("cv.pdf"), pytest.raises(SourceBusy):
        with SourceLeases(tmp_path).hold("cv.pdf"):
            pass


def test_another_source_is_not_blocked(tmp_path: Path) -> None:
    with SourceLeases(tmp_path).hold("cv.pdf"), SourceLeases(tmp_path).hold("other.pdf"):
        pass


def test_the_source_is_free_again_after_the_block(tmp_path: Path) -> None:
    with SourceLeases(tmp_path).hold("cv.pdf"):
        pass
    with SourceLeases(tmp_path).hold("cv.pdf"):
        pass


def test_the_source_is_free_again_after_the_block_failed(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError), SourceLeases(tmp_path).hold("cv.pdf"):
        raise RuntimeError
    with SourceLeases(tmp_path).hold("cv.pdf"):
        pass


def test_the_lock_file_is_named_by_the_hash_of_the_source(tmp_path: Path) -> None:
    with SourceLeases(tmp_path / "jobs").hold("cv.pdf"):
        pass
    assert (tmp_path / "jobs" / f"{hashlib.sha256(b'cv.pdf').hexdigest()}.lock").exists()


def test_held_is_true_only_while_the_lease_lasts(tmp_path: Path) -> None:
    leases = SourceLeases(tmp_path)
    with leases.hold("cv.pdf"):
        during = leases.held("cv.pdf")
    assert (during, leases.held("cv.pdf")) == (True, False)


def test_a_source_nobody_took_is_not_held(tmp_path: Path) -> None:
    assert SourceLeases(tmp_path).held("never.pdf") is False


def test_a_killed_process_frees_its_lease(tmp_path: Path) -> None:
    holder = subprocess.Popen([sys.executable, "-c", HOLDER, str(tmp_path), "cv.pdf"], stdout=subprocess.PIPE, text=True)
    try:
        assert holder.stdout.readline().strip() == "held"
        heldwhile = SourceLeases(tmp_path).held("cv.pdf")
    finally:
        holder.kill()
        holder.wait(timeout=30)
    assert (heldwhile, held_after_death(SourceLeases(tmp_path), "cv.pdf")) == (True, False)


def test_a_job_starting_during_a_short_probe_is_not_busy(tmp_path: Path) -> None:
    leases = SourceLeases(tmp_path / "jobs")
    entered = threading.Event()

    def brief_holder() -> None:
        with leases.hold("cv.pdf"):
            entered.set()
            time.sleep(0.2)

    thread = threading.Thread(target=brief_holder)
    thread.start()
    assert entered.wait(timeout=5)
    with leases.hold("cv.pdf"):
        pass  # the short wait outlasts the probe, so no SourceBusy
    thread.join()
