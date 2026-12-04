from __future__ import annotations

import json
from urllib.error import URLError

import pytest

from app.validation import build_registry, validate_instance


def _write_json(path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


class _Response:
    def __init__(self, payload: dict):
        self._data = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._data

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_build_registry_fetches_and_then_uses_cache(monkeypatch, tmp_path) -> None:
    repo_root = tmp_path / "repo"
    _write_json(
        repo_root / "source/schemas/local.json",
        {
            "$id": "https://example.local/root.json",
            "type": "object",
            "properties": {"child": {"$ref": "https://ucp.dev/2026-08-25/schemas/foo.json"}},
            "required": ["child"],
        },
    )

    calls: list[str] = []

    def fake_urlopen(uri: str, timeout: int = 30):
        calls.append(uri)
        if uri.endswith("/schemas/profile.json"):
            return _Response({"$id": uri, "$defs": {"business_schema": {"type": "object"}}})
        if uri.endswith("/schemas/foo.json"):
            return _Response(
                {
                    "$id": uri,
                    "type": "object",
                    "properties": {"value": {"type": "string"}},
                    "required": ["value"],
                }
            )
        raise AssertionError(f"Unexpected URI: {uri}")

    monkeypatch.setattr("app.validation.urlopen", fake_urlopen)

    registry = build_registry(repo_root)
    root_schema = json.loads((repo_root / "source/schemas/local.json").read_text(encoding="utf-8"))
    assert validate_instance(root_schema, {"child": {"value": "ok"}}, registry) == []
    assert any(uri.endswith("/schemas/profile.json") for uri in calls)
    assert any(uri.endswith("/schemas/foo.json") for uri in calls)

    def no_network(*args, **kwargs):
        raise AssertionError("Network should not be used when cache exists")

    monkeypatch.setattr("app.validation.urlopen", no_network)
    registry_cached = build_registry(repo_root)
    assert validate_instance(root_schema, {"child": {"value": "ok"}}, registry_cached) == []


def test_build_registry_raises_when_remote_schema_unavailable(monkeypatch, tmp_path) -> None:
    repo_root = tmp_path / "repo"
    _write_json(
        repo_root / "source/schemas/local.json",
        {
            "$id": "https://example.local/root.json",
            "type": "object",
            "properties": {"child": {"$ref": "https://ucp.dev/2026-08-25/schemas/foo.json"}},
        },
    )

    def failing_urlopen(uri: str, timeout: int = 30):
        raise URLError("offline")

    monkeypatch.setattr("app.validation.urlopen", failing_urlopen)

    with pytest.raises(RuntimeError, match="Unable to resolve remote schema"):
        build_registry(repo_root)
