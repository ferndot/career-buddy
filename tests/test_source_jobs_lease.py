"""SourceJobs across processes: the lease makes a source busy for every SourceJobs on the data folder, and the status file follows the job."""

import asyncio
from pathlib import Path

import pytest

from career_buddy.adapters.jobs.source_lease import SourceLeases
from career_buddy.adapters.jobs.status_file import JobStatus, StatusFiles
from career_buddy.application.ports import SourceBusy
from career_buddy.composition import new_jobs

SOURCE = "cv.pdf"


def status(data_dir: Path) -> JobStatus | None:
    return StatusFiles(data_dir / "jobs", SourceLeases(data_dir / "jobs")).read(SOURCE)


def leased(data_dir: Path) -> bool:
    return SourceLeases(data_dir / "jobs").held(SOURCE)


async def finished() -> str:
    return "ok"


async def failing() -> str:
    raise RuntimeError("boom")


def test_a_source_running_in_another_process_is_busy(tmp_path: Path) -> None:
    async def scenario() -> None:
        started, release = asyncio.Event(), asyncio.Event()

        async def work() -> None:
            started.set()
            await release.wait()

        first = asyncio.create_task(new_jobs(tmp_path).run(SOURCE, work, background=False))
        await started.wait()
        try:
            await new_jobs(tmp_path).run(SOURCE, finished, background=False)
        finally:
            release.set()
            await first

    with pytest.raises(SourceBusy):
        asyncio.run(scenario())


def test_the_lease_is_held_while_the_work_runs(tmp_path: Path) -> None:
    async def work() -> bool:
        return leased(tmp_path)

    assert asyncio.run(new_jobs(tmp_path).run(SOURCE, work, background=False)) is True


def test_the_lease_is_free_after_the_work_finished(tmp_path: Path) -> None:
    asyncio.run(new_jobs(tmp_path).run(SOURCE, finished, background=False))
    assert leased(tmp_path) is False


def test_the_lease_is_free_after_the_work_failed(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError):
        asyncio.run(new_jobs(tmp_path).run(SOURCE, failing, background=False))
    assert leased(tmp_path) is False


def test_a_background_job_keeps_the_lease_until_it_ends(tmp_path: Path) -> None:
    async def scenario() -> tuple[bool, bool]:
        release = asyncio.Event()

        async def work() -> None:
            await release.wait()

        await new_jobs(tmp_path).run(SOURCE, work, background=True)
        during = leased(tmp_path)
        release.set()
        await asyncio.sleep(0.2)  # the task ends and lets go on its own
        return during, leased(tmp_path)

    assert asyncio.run(scenario()) == (True, False)


def test_a_busy_source_does_not_disturb_the_status_of_the_running_job(tmp_path: Path) -> None:
    async def scenario() -> JobStatus | None:
        started, release = asyncio.Event(), asyncio.Event()

        async def work() -> None:
            started.set()
            await release.wait()

        first = asyncio.create_task(new_jobs(tmp_path).run(SOURCE, work, background=False))
        await started.wait()
        with pytest.raises(SourceBusy):
            await new_jobs(tmp_path).run(SOURCE, finished, background=False)
        during = status(tmp_path)
        release.set()
        await first
        return during

    assert asyncio.run(scenario()).state == "running"


def test_a_report_is_written_to_the_status_file(tmp_path: Path) -> None:
    jobs = new_jobs(tmp_path)

    async def work() -> JobStatus | None:
        jobs.report(SOURCE, "Reading the file", 30)
        return status(tmp_path)

    assert asyncio.run(jobs.run(SOURCE, work, background=False)) == JobStatus("Reading the file", 30, "running")


def test_a_report_without_progress_writes_none(tmp_path: Path) -> None:
    jobs = new_jobs(tmp_path)

    async def work() -> JobStatus | None:
        jobs.report(SOURCE, "Asking the model")
        return status(tmp_path)

    assert asyncio.run(jobs.run(SOURCE, work, background=False)).progress is None


def test_a_finished_job_reads_as_done(tmp_path: Path) -> None:
    asyncio.run(new_jobs(tmp_path).run(SOURCE, finished, background=False))
    assert status(tmp_path) == JobStatus("Done", 100, "done")


def test_a_failed_foreground_job_leaves_no_status(tmp_path: Path) -> None:
    with pytest.raises(RuntimeError):
        asyncio.run(new_jobs(tmp_path).run(SOURCE, failing, background=False))
    assert status(tmp_path) is None


def test_forgetting_a_source_removes_its_status(tmp_path: Path) -> None:
    jobs = new_jobs(tmp_path)
    asyncio.run(jobs.run(SOURCE, finished, background=False))
    jobs.forget(SOURCE)
    assert status(tmp_path) is None


def test_a_job_of_this_folder_is_readable_through_any_source_jobs(tmp_path: Path) -> None:
    asyncio.run(new_jobs(tmp_path).run(SOURCE, finished, background=False))
    assert new_jobs(tmp_path).file_status(SOURCE) == JobStatus("Done", 100, "done")


def test_draining_waits_for_a_background_job(tmp_path: Path) -> None:
    async def scenario() -> JobStatus | None:
        jobs = new_jobs(tmp_path)

        async def work() -> None:
            await asyncio.sleep(0.1)

        await jobs.run(SOURCE, work, background=True)
        await jobs.drain()
        return status(tmp_path)

    assert asyncio.run(scenario()) == JobStatus("Done", 100, "done")


def test_draining_does_not_raise_for_a_background_job_that_failed(tmp_path: Path) -> None:
    async def scenario() -> JobStatus | None:
        jobs = new_jobs(tmp_path)
        await jobs.run(SOURCE, failing, background=True)
        await jobs.drain()
        return status(tmp_path)

    assert asyncio.run(scenario()).state == "failed"
