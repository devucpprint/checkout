from __future__ import annotations

from datetime import datetime
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from app.clock import Clock
from app.main import create_app, run


def test_clock_now_returns_timezone_aware_datetime() -> None:
    now = Clock().now()
    assert isinstance(now, datetime)
    assert now.tzinfo is not None


def test_discovery_uses_public_base_url_env(monkeypatch, tmp_path: Path) -> None:
    catalog = tmp_path / "products.csv"
    catalog.write_text(
        "product_id,product_title,description,option_id,option_label,width_mm,height_mm,pages,media,color,price_1,price_100,price_1000,currency\n"
        "flyer,Flyer,Desc,opt,Label,148,210,2,coated,cmyk,100,200,300,EUR\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("PUBLIC_BASE_URL", "https://demo.example.com/")
    monkeypatch.setenv("CATALOG_CSV", str(catalog))

    app = create_app()
    with TestClient(app, raise_server_exceptions=False) as client:
        discovery = client.get("/.well-known/ucp").json()
    endpoint = discovery["ucp"]["services"]["dev.ucp.shopping"][0]["endpoint"]
    assert endpoint == "https://demo.example.com/ucp"


def test_idempotency_conflict_returns_409(client) -> None:
    key = str(uuid4())
    headers = {
        "Request-Id": str(uuid4()),
        "UCP-Agent": 'profile="https://platform.example/.well-known/ucp"',
        "Idempotency-Key": key,
    }

    first = client.post(
        "/ucp/checkout-sessions",
        json={"line_items": [{"id": "li1", "item": {"id": "flyer"}, "quantity": 1}]},
        headers=headers,
    )
    assert first.status_code == 201

    second = client.post(
        "/ucp/checkout-sessions",
        json={"line_items": [{"id": "li2", "item": {"id": "business_cards"}, "quantity": 1}]},
        headers={**headers, "Request-Id": str(uuid4())},
    )
    assert second.status_code == 409


def test_run_invokes_uvicorn(monkeypatch) -> None:
    calls: dict = {}

    class DummySettings:
        host = "0.0.0.0"
        port = 8080

    monkeypatch.setattr("app.main.Settings.from_env", lambda: DummySettings())

    def fake_run(app_ref, host, port, factory):
        calls["app_ref"] = app_ref
        calls["host"] = host
        calls["port"] = port
        calls["factory"] = factory

    monkeypatch.setattr("app.main.uvicorn.run", fake_run)
    run()

    assert calls == {"app_ref": "app.main:create_app", "host": "0.0.0.0", "port": 8080, "factory": True}
