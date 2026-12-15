"""Service status pings, with the network mocked."""

from __future__ import annotations

from collections.abc import Iterator

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import app as app_module
from backend.app import app, get_http


@pytest.fixture
def calls(client: TestClient) -> Iterator[list[str]]:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.host)
        if request.url.host == "api.steampowered.com":
            raise httpx.ConnectError("down")
        return httpx.Response(401 if request.url.host == "api.igdb.com" else 503)

    app.dependency_overrides[get_http] = lambda: httpx.AsyncClient(
        transport=httpx.MockTransport(handler)
    )
    app_module._health.clear()
    yield seen
    app_module._health.clear()


def test_health_reports_each_service_and_caches(
    client: TestClient, calls: list[str]
) -> None:
    states = {
        s: client.get(f"/api/health/{s}").json()["online"] for s in app_module.SERVICES
    }
    assert states == {"steam": False, "igdb": True, "backloggd": False}
    client.get("/api/health/igdb")
    assert len(calls) == 3
    assert client.get("/api/health/other").status_code == 422
