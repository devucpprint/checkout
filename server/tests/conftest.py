from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.clock import FrozenClock
from app.main import create_app


@pytest.fixture
def client() -> TestClient:
    app = create_app()
    with TestClient(app, raise_server_exceptions=False) as test_client:
        test_client.app.state.store.clock = FrozenClock(datetime(2026, 1, 1, tzinfo=timezone.utc))
        yield test_client


def request_headers(*, include_idempotency: bool = True) -> dict[str, str]:
    headers = {
        "Request-Id": str(uuid4()),
        "UCP-Agent": 'profile="https://platform.example/.well-known/ucp"',
    }
    if include_idempotency:
        headers["Idempotency-Key"] = str(uuid4())
    return headers


def mcp_meta(*, include_idempotency: bool = True) -> dict:
    meta = {"ucp-agent": {"profile": "https://platform.example/.well-known/ucp"}}
    if include_idempotency:
        meta["idempotency-key"] = str(uuid4())
    return meta