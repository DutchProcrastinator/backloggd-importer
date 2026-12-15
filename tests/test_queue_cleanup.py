"""Removing, cancelling and banning queued jobs."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend import queue


def _fill(db_path: Path) -> dict[str, int]:
    conn = queue.connect(db_path)
    ids = {
        s: queue.enqueue(conn, f"steam:{n}")
        for n, s in enumerate(
            ["running", "pending", "ready", "failed", "done"], start=1
        )
    }
    for state, job_id in ids.items():
        queue.set_status(conn, job_id, state)
    conn.close()
    return ids


def _states(client: TestClient) -> set[str]:
    return {job["status"] for job in client.get("/api/jobs").json()}


def test_remove_drops_a_job_unless_it_is_running(
    client: TestClient, db_path: Path
) -> None:
    ids = _fill(db_path)
    assert client.delete(f"/api/jobs/{ids['failed']}").status_code == 200
    assert client.delete(f"/api/jobs/{ids['failed']}").status_code == 409
    assert client.delete(f"/api/jobs/{ids['running']}").status_code == 409
    assert _states(client) == {"running", "pending", "ready", "done"}


def test_cancel_waiting_keeps_running_stuck_and_done(
    client: TestClient, db_path: Path
) -> None:
    _fill(db_path)
    assert client.post("/api/jobs/cancel-waiting").json() == {"removed": 2}
    assert _states(client) == {"running", "failed", "done"}


def test_clear_empties_the_list_but_keeps_running_and_stuck(
    client: TestClient, db_path: Path
) -> None:
    _fill(db_path)
    assert client.post("/api/jobs/clear").json() == {"removed": 3}
    assert _states(client) == {"running", "failed"}


def test_ban_drops_unfinished_jobs_for_that_app_only(
    client: TestClient, db_path: Path
) -> None:
    _fill(db_path)
    for app_id in (1, 4, 5):
        client.post("/api/banned", json={"appid": app_id})
    jobs = client.get("/api/jobs").json()
    assert {job["appid"] for job in jobs} == {1, 2, 3, 5}  # running and done stay
