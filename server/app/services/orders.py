from __future__ import annotations

from app.store import InMemoryStore


def get_order(store: InMemoryStore, order_id: str) -> dict | None:
    return store.get_order(order_id)


def submit_line_content(store: InMemoryStore, order_id: str, line_item_id: str, payload: dict) -> dict:
    return store.submit_content(order_id, line_item_id, payload)


def approve_line_proof(
    store: InMemoryStore,
    order_id: str,
    line_item_id: str,
    approval_status: str,
    proof_artifact_id: str,
    content_version: str,
    reason: str | None,
) -> dict:
    return store.approve_proof(order_id, line_item_id, approval_status, proof_artifact_id, content_version, reason)


def request_order_cancellation(store: InMemoryStore, order_id: str, reason: str | None) -> dict:
    return store.cancel_order(order_id, reason)