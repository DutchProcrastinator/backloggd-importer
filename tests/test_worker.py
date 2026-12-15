"""Tests for the queue claim helpers and the import worker loop."""

from __future__ import annotations

import asyncio
from pathlib import Path

from backend import queue, worker
from backend.backloggd import BackloggdOfflineError
from backend.igdb import GameMatch, Lookup


async def resolve(title: str) -> Lookup:
    return Lookup(GameMatch(name=title, slug=title.lower()))


def _conn_with(db_path: Path, *titles: str) -> object:
    conn = queue.connect(db_path)
    for title in titles:
        queue.enqueue(conn, title)
    return conn


def test_claim_next_returns_oldest_pending_and_marks_running(db_path: Path) -> None:
    conn = _conn_with(db_path, "Hades", "Celeste")
    row = queue.claim_next(conn)
    assert row is not None and (row["id"], row["title"]) == (1, "Hades")
    assert queue.count_by_status(conn) == {"running": 1, "pending": 1}
    conn.close()


def test_claim_next_empty_queue_returns_none(db_path: Path) -> None:
    conn = _conn_with(db_path)
    assert queue.claim_next(conn) is None
    conn.close()


def test_process_next_marks_done_on_success(db_path: Path) -> None:
    conn = _conn_with(db_path, "Hades")
    seen: list[str] = []

    async def sync(
        slug: str, play_status: str, list_name: str | None, only_new: bool
    ) -> None:
        seen.append(slug)

    assert (
        asyncio.run(worker.process_next(conn, resolve, sync))
        is worker.Outcome.PROCESSED
    )
    assert seen == ["hades"]
    assert queue.count_by_status(conn) == {"done": 1}
    conn.close()


def test_process_next_marks_failed_and_continues(db_path: Path) -> None:
    conn = _conn_with(db_path, "Broken", "Celeste")

    async def sync(
        slug: str, play_status: str, list_name: str | None, only_new: bool
    ) -> None:
        if slug == "broken":
            raise RuntimeError("boom")

    async def drain() -> None:
        while await worker.process_next(conn, resolve, sync) is not worker.Outcome.IDLE:
            pass

    asyncio.run(drain())
    assert queue.count_by_status(conn) == {"failed": 1, "done": 1}
    conn.close()


def test_run_worker_drains_queue_then_stops(db_path: Path) -> None:
    conn = _conn_with(db_path, "A", "B")
    seen: list[str] = []

    async def sync(
        slug: str, play_status: str, list_name: str | None, only_new: bool
    ) -> None:
        seen.append(slug)

    async def main() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(
            worker.run_worker(
                conn, resolve, sync, delay_seconds=0, idle_seconds=0, stop=stop
            )
        )
        while len(seen) < 2:
            await asyncio.sleep(0.01)
        stop.set()
        await task

    asyncio.run(main())
    assert seen == ["a", "b"]
    assert queue.count_by_status(conn) == {"done": 2}
    conn.close()


def test_requeue_running_recovers_crashed_jobs(db_path: Path) -> None:
    conn = _conn_with(db_path, "Hades", "Celeste")
    queue.claim_next(conn)  # simulate a worker that died mid-job
    assert queue.requeue_running(conn) == 1
    assert queue.count_by_status(conn) == {"pending": 2}
    conn.close()


def test_offline_job_waits_as_ready_and_later_jobs_are_still_matched(
    db_path: Path,
) -> None:
    conn = _conn_with(db_path, "Hades", "Celeste")
    matched: list[str] = []

    async def counting_resolve(title: str) -> Lookup:
        matched.append(title)
        return await resolve(title)

    async def down(
        slug: str, play_status: str, list_name: str | None, only_new: bool
    ) -> None:
        raise BackloggdOfflineError("503")

    async def up(
        slug: str, play_status: str, list_name: str | None, only_new: bool
    ) -> None:
        pass

    async def main() -> None:
        first = await worker.process_next(conn, counting_resolve, down)
        assert first is worker.Outcome.OFFLINE
        await worker.process_next(conn, counting_resolve, down, online=False)
        assert queue.count_by_status(conn) == {"ready": 2}
        # A ready job is left alone while offline.
        idle = await worker.process_next(conn, counting_resolve, down, online=False)
        assert idle is worker.Outcome.IDLE
        while (
            await worker.process_next(conn, counting_resolve, up)
            is not worker.Outcome.IDLE
        ):
            pass

    asyncio.run(main())
    assert queue.count_by_status(conn) == {"done": 2}
    assert matched == ["Hades", "Celeste"]  # nothing was looked up twice
    conn.close()


def test_run_worker_pauses_syncing_after_an_outage_then_retries(db_path: Path) -> None:
    conn = _conn_with(db_path, "Hades")
    attempts: list[str] = []

    async def flaky(
        slug: str, play_status: str, list_name: str | None, only_new: bool
    ) -> None:
        attempts.append(slug)
        if len(attempts) == 1:
            raise BackloggdOfflineError("down")

    async def main() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(
            worker.run_worker(
                conn,
                resolve,
                flaky,
                delay_seconds=0,
                idle_seconds=0.01,
                offline_seconds=0.05,
                stop=stop,
            )
        )
        async with asyncio.timeout(5):
            while queue.count_by_status(conn) != {"done": 1}:
                await asyncio.sleep(0.01)
        stop.set()
        await task

    asyncio.run(main())
    assert attempts == ["hades", "hades"]
    conn.close()
