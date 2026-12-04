from __future__ import annotations

from app.store import InMemoryStore


def create_checkout(store: InMemoryStore, payload: dict) -> dict:
    return store.create_checkout(payload)


def get_checkout(store: InMemoryStore, checkout_id: str) -> dict | None:
    return store.get_checkout(checkout_id)


def update_checkout(store: InMemoryStore, checkout_id: str, payload: dict) -> dict:
    return store.update_checkout(checkout_id, payload)


def complete_checkout(store: InMemoryStore, checkout_id: str, payload: dict, base_url: str) -> dict:
    return store.complete_checkout(checkout_id, payload, base_url)