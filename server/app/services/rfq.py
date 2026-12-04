from __future__ import annotations

from app.store import InMemoryStore


def create_quote_request(store: InMemoryStore, payload: dict) -> dict:
    return store.create_rfq(payload)


def get_quote_request(store: InMemoryStore, rfq_id: str) -> dict | None:
    return store.get_rfq(rfq_id)