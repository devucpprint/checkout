from __future__ import annotations

from uuid import uuid4

from app.envelope import business_error
from app.errors import IdempotencyConflict
from app.transports import mcp_tools


class DummyStore:
    def __init__(self) -> None:
        self.cached = None
        self.raise_conflict = False
        self.saved: list[tuple[str | None, str]] = []

    def check_idempotency(self, key, operation, payload):
        if self.raise_conflict:
            raise IdempotencyConflict()
        return self.cached

    def save_idempotency(self, key, operation, payload, response):
        self.saved.append((key, operation))


def _meta(include_idempotency: bool) -> dict:
    meta = {"ucp-agent": {"profile": "https://platform.example/.well-known/ucp"}}
    if include_idempotency:
        meta["idempotency-key"] = str(uuid4())
    return meta


def test_call_tool_rejects_bad_tool_name() -> None:
    result = mcp_tools.call_tool(DummyStore(), 123, {}, "https://example.test/ucp")
    assert result["isError"] is True
    assert result["structuredContent"]["messages"][0]["code"] == "error.tool_not_found"


def test_call_tool_uses_cached_result() -> None:
    store = DummyStore()
    store.cached = {"ucp": {"status": "success"}, "id": "cached"}
    result = mcp_tools.call_tool(
        store,
        "create_checkout",
        {"meta": _meta(True), "checkout": {"line_items": [{"id": "li1", "item": {"id": "flyer"}, "quantity": 1}]}},
        "https://example.test/ucp",
    )
    assert result["isError"] is False
    assert result["structuredContent"]["id"] == "cached"


def test_call_tool_dispatches_all_branches_and_saves_idempotency(monkeypatch) -> None:
    store = DummyStore()

    monkeypatch.setattr(
        mcp_tools.checkout_service,
        "create_checkout",
        lambda *_: {"ucp": {"status": "success"}, "tool": "create_checkout"},
    )
    monkeypatch.setattr(mcp_tools.checkout_service, "get_checkout", lambda *_: None)
    monkeypatch.setattr(
        mcp_tools.checkout_service,
        "update_checkout",
        lambda *_: {"ucp": {"status": "success"}, "tool": "update_checkout"},
    )
    monkeypatch.setattr(
        mcp_tools.checkout_service,
        "complete_checkout",
        lambda *_: {"ucp": {"status": "success"}, "tool": "complete_checkout"},
    )
    monkeypatch.setattr(
        mcp_tools.checkout_service,
        "cancel_checkout",
        lambda *_: {"ucp": {"status": "success"}, "tool": "cancel_checkout"},
    )

    monkeypatch.setattr(mcp_tools.order_service, "get_order", lambda *_: None)
    monkeypatch.setattr(
        mcp_tools.order_service,
        "submit_line_content",
        lambda *_: {"ucp": {"status": "success"}, "tool": "submit_line_content"},
    )
    monkeypatch.setattr(
        mcp_tools.order_service,
        "approve_line_proof",
        lambda *_: {"ucp": {"status": "success"}, "tool": "approve_line_proof"},
    )
    monkeypatch.setattr(
        mcp_tools.order_service,
        "request_order_cancellation",
        lambda *_: {"ucp": {"status": "success"}, "tool": "request_order_cancellation"},
    )

    monkeypatch.setattr(
        mcp_tools.rfq_service,
        "create_quote_request",
        lambda *_: {"ucp": {"status": "success"}, "tool": "create_quote_request"},
    )
    monkeypatch.setattr(mcp_tools.rfq_service, "get_quote_request", lambda *_: None)

    mutating = [
        ("create_checkout", {"checkout": {"line_items": []}}),
        ("update_checkout", {"id": "chk_1", "checkout": {}}),
        ("complete_checkout", {"id": "chk_1", "checkout": {}}),
        ("cancel_checkout", {"id": "chk_1"}),
        ("create_quote_request", {"quote_request": {}}),
        ("submit_line_content", {"order_id": "ord_1", "line_item_id": "li_1", "content": {}}),
        (
            "approve_line_proof",
            {
                "order_id": "ord_1",
                "line_item_id": "li_1",
                "approval_status": "approved",
                "proof_artifact_id": "proof_1",
                "content_version": "v1",
            },
        ),
        ("request_order_cancellation", {"order_id": "ord_1", "reason": "buyer"}),
    ]

    for tool_name, args in mutating:
        payload = {"meta": _meta(True), **args}
        result = mcp_tools.call_tool(store, tool_name, payload, "https://example.test/ucp")
        assert result["isError"] is False

    assert len(store.saved) == len(mutating)

    get_checkout = mcp_tools.call_tool(
        store,
        "get_checkout",
        {"meta": _meta(False), "id": "chk_missing"},
        "https://example.test/ucp",
    )
    assert get_checkout["isError"] is True
    assert get_checkout["structuredContent"]["messages"][0]["code"] == "error.checkout_not_found"

    get_order = mcp_tools.call_tool(
        store,
        "get_order",
        {"meta": _meta(False), "id": "ord_missing"},
        "https://example.test/ucp",
    )
    assert get_order["structuredContent"]["messages"][0]["code"] == "error.order_not_found"

    get_rfq = mcp_tools.call_tool(
        store,
        "get_quote_request",
        {"meta": _meta(False), "id": "rfq_missing"},
        "https://example.test/ucp",
    )
    assert get_rfq["structuredContent"]["messages"][0]["code"] == "error.rfq_not_found"


def test_call_tool_handles_invalid_meta_and_idempotency_conflict() -> None:
    store = DummyStore()
    invalid_meta = mcp_tools.call_tool(
        store,
        "create_checkout",
        {"meta": {}, "checkout": {"line_items": []}},
        "https://example.test/ucp",
    )
    assert invalid_meta["isError"] is True
    assert invalid_meta["structuredContent"]["messages"][0]["code"] == "error.invalid_meta"

    store.raise_conflict = True
    conflict = mcp_tools.call_tool(
        store,
        "create_checkout",
        {"meta": _meta(True), "checkout": {"line_items": []}},
        "https://example.test/ucp",
    )
    assert conflict["isError"] is True
    assert conflict["structuredContent"]["messages"][0]["code"] == "error.idempotency_conflict"


def test_call_tool_cached_business_error_is_marked_error() -> None:
    store = DummyStore()
    store.cached = business_error("error.cached", "cached failure")
    result = mcp_tools.call_tool(
        store,
        "create_checkout",
        {"meta": _meta(True), "checkout": {"line_items": []}},
        "https://example.test/ucp",
    )
    assert result["isError"] is True
