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
    with TestClient(app) as test_client:
        test_client.app.state.store.clock = FrozenClock(datetime(2026, 1, 1, tzinfo=timezone.utc))
        yield test_client


def print_headers() -> dict[str, str]:
    return {
        "Request-Id": str(uuid4()),
        "Idempotency-Key": str(uuid4()),
        "UCP-Agent": 'profile="https://platform.example/.well-known/ucp"',
    }


def print_headers_no_idempotency() -> dict[str, str]:
    return {
        "Request-Id": str(uuid4()),
        "UCP-Agent": 'profile="https://platform.example/.well-known/ucp"',
    }