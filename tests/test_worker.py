"""Tests for the queue claim helpers and the import worker loop."""

from __future__ import annotations

import asyncio
from pathlib import Path

from backend import queue, worker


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

    async def handler(title: str, play_status: str) -> None:
        seen.append(title)

    assert asyncio.run(worker.process_next(conn, handler)) is True
    assert seen == ["Hades"]
    assert queue.count_by_status(conn) == {"done": 1}
    conn.close()


def test_process_next_marks_failed_and_continues(db_path: Path) -> None:
    conn = _conn_with(db_path, "Broken", "Celeste")

    async def handler(title: str, play_status: str) -> None:
        if title == "Broken":
            raise RuntimeError("boom")

    async def drain() -> None:
        while await worker.process_next(conn, handler):
            pass

    asyncio.run(drain())
    assert queue.count_by_status(conn) == {"failed": 1, "done": 1}
    conn.close()


def test_run_worker_drains_queue_then_stops(db_path: Path) -> None:
    conn = _conn_with(db_path, "A", "B")
    seen: list[str] = []

    async def handler(title: str, play_status: str) -> None:
        seen.append(title)

    async def main() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(
            worker.run_worker(conn, handler, delay_seconds=0, idle_seconds=0, stop=stop)
        )
        while len(seen) < 2:
            await asyncio.sleep(0.01)
        stop.set()
        await task

    asyncio.run(main())
    assert seen == ["A", "B"]
    assert queue.count_by_status(conn) == {"done": 2}
    conn.close()


def test_requeue_running_recovers_crashed_jobs(db_path: Path) -> None:
    conn = _conn_with(db_path, "Hades", "Celeste")
    queue.claim_next(conn)  # simulate a worker that died mid-job
    assert queue.requeue_running(conn) == 1
    assert queue.count_by_status(conn) == {"pending": 2}
    conn.close()
