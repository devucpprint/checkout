from __future__ import annotations

from datetime import datetime, timezone

from app.catalog import Catalog, CatalogProduct, CatalogVariant
from app.clock import FrozenClock
from app.envelope import base_ucp
from app.store import IdempotencyRecord, InMemoryStore, TimedRecord


def _catalog() -> Catalog:
    flyer = CatalogVariant(
        product_id="flyer",
        product_title="Flyer",
        description="desc",
        option_id="flyer_135gsm",
        option_label="135gsm",
        width_mm=148,
        height_mm=210,
        pages=2,
        media="coated_135gsm",
        color="cmyk",
        price_1=100,
        price_100=200,
        price_1000=300,
        currency="EUR",
    )
    cards = CatalogVariant(
        product_id="business_cards",
        product_title="Business Cards",
        description="desc",
        option_id="cards_16pt",
        option_label="16pt",
        width_mm=89,
        height_mm=51,
        pages=2,
        media="cardstock_16pt",
        color="cmyk",
        price_1=150,
        price_100=250,
        price_1000=350,
        currency="EUR",
    )
    return Catalog(
        {
            "flyer": CatalogProduct("flyer", "Flyer", "desc", {"flyer_135gsm": flyer}),
            "business_cards": CatalogProduct("business_cards", "Business Cards", "desc", {"cards_16pt": cards}),
        }
    )


def _store() -> InMemoryStore:
    return InMemoryStore(
        clock=FrozenClock(datetime(2026, 1, 1, tzinfo=timezone.utc)),
        catalog=_catalog(),
        ttl_seconds=3600,
        max_records=2000,
        auto_approve_proofs=False,
    )


def _checkout_payload(print_line: bool = True) -> dict:
    line = {"id": "li1", "item": {"id": "flyer"}, "quantity": 1}
    if print_line:
        line["print"] = {
            "specification": {
                "format": "compact",
                "compact": {
                    "copies": 100,
                    "dimensions_mm": {"width": 148, "height": 210},
                    "pages": 2,
                    "media": "coated_135gsm",
                    "color": {"mode": "cmyk"},
                },
            }
        }
    return {"line_items": [line]}


def _rfq_payload(checkout_id: str) -> dict:
    return {
        "response_mode": "immediate",
        "checkout_id": checkout_id,
        "line_items": [
            {
                "line_item_id": "li1",
                "item": {"id": "flyer"},
                "selected_options": [{"id": "flyer_135gsm"}],
                "specification": {"format": "compact", "compact": {"copies": 100}},
            }
        ],
    }


def test_store_purge_and_idempotency_paths() -> None:
    store = _store()
    now = store.clock.now()
    store.checkouts["old"] = TimedRecord(created_at=now.replace(year=2025), value={})
    store.rfqs["old"] = TimedRecord(created_at=now.replace(year=2025), value={})
    store.orders["old"] = TimedRecord(created_at=now.replace(year=2025), value={})
    store.idempotency["old"] = IdempotencyRecord(request_hash="x", response={}, created_at=now.replace(year=2025))
    store._purge()
    assert store.checkouts == {}
    assert store.rfqs == {}
    assert store.orders == {}
    assert store.idempotency == {}

    payload = {"a": 1}
    assert store.check_idempotency(None, "op", payload) is None
    store.save_idempotency("k1", "op", payload, {"ok": True})
    assert store.check_idempotency("k1", "op", payload) == {"ok": True}


def test_store_update_and_complete_checkout_validation_paths() -> None:
    store = _store()
    assert store.update_checkout("missing", {})["messages"][0]["code"] == "error.checkout_not_found"
    assert store.complete_checkout("missing", {}, "https://example.test/ucp")["messages"][0]["code"] == "error.checkout_not_found"

    checkout = store.create_checkout(_checkout_payload())
    checkout_id = checkout["id"]

    bad_update = store.update_checkout(checkout_id, {"print": "x"})
    assert bad_update["messages"][0]["code"] == "error.invalid_field"

    store.cancel_checkout(checkout_id)
    assert store.update_checkout(checkout_id, {})["messages"][0]["code"] == "error.checkout_canceled"
    assert store.complete_checkout(checkout_id, {}, "https://example.test/ucp")["messages"][0]["code"] == "error.checkout_canceled"


def test_store_quote_selection_and_completion_guard_paths() -> None:
    store = _store()
    checkout = store.create_checkout(_checkout_payload())
    cid = checkout["id"]

    no_options = store.update_checkout(cid, {"print": {"selected_option_id": "qopt"}})
    assert no_options["messages"][0]["code"] == "error.quote_missing"

    rfq = store.create_rfq(_rfq_payload(cid))
    wrong_option = store.update_checkout(cid, {"print": {"selected_option_id": "does-not-exist"}})
    assert wrong_option["messages"][0]["code"] == "error.quote_option_missing"

    selected = rfq["options"][0]
    selected["expires_at"] = "2000-01-01T00:00:00Z"
    expired = store.update_checkout(cid, {"print": {"selected_option_id": selected["id"]}})
    assert expired["messages"][0]["code"] == "error.quote_expired"

    rfq = store.create_rfq(_rfq_payload(cid))
    updated = store.update_checkout(cid, {"print": {"selected_option_id": rfq["options"][0]["id"]}})
    assert updated["status"] == "ready_for_complete"

    bad_payment = store.complete_checkout(cid, {"payment": {"instruments": [{"handler_id": "nope"}]}}, "https://example.test/ucp")
    assert bad_payment["messages"][0]["code"] == "error.payment_handler"

    state = store.get_checkout(cid)
    state["print"]["selected_option"]["binding"] = False
    not_binding = store.complete_checkout(
        cid,
        {"payment": {"instruments": [{"handler_id": "demo"}]}},
        "https://example.test/ucp",
    )
    assert not_binding["messages"][0]["code"] == "error.quote_not_binding"

    state["print"]["selected_option"]["binding"] = True
    state["print"]["selected_option"]["expires_at"] = "2000-01-01T00:00:00Z"
    expired = store.complete_checkout(
        cid,
        {"payment": {"instruments": [{"handler_id": "demo"}]}},
        "https://example.test/ucp",
    )
    assert expired["messages"][0]["code"] == "error.quote_expired"


def test_store_create_rfq_error_paths() -> None:
    store = _store()
    assert store.create_rfq({"checkout_id": "missing", "line_items": [{}]})["messages"][0]["code"] == "error.checkout_not_found"

    checkout = store.create_checkout(_checkout_payload())
    cid = checkout["id"]
    store.cancel_checkout(cid)
    assert store.create_rfq(_rfq_payload(cid))["messages"][0]["code"] == "error.checkout_canceled"

    checkout2 = store.create_checkout(_checkout_payload())
    cid2 = checkout2["id"]
    rfq = store.create_rfq(_rfq_payload(cid2))
    store.update_checkout(cid2, {"print": {"selected_option_id": rfq["options"][0]["id"]}})
    store.complete_checkout(cid2, {"payment": {"instruments": [{"handler_id": "demo"}]}}, "https://example.test/ucp")
    assert store.create_rfq(_rfq_payload(cid2))["messages"][0]["code"] == "error.checkout_completed"

    assert store.create_rfq({"line_items": []})["messages"][0]["code"] == "error.empty_rfq"
    assert store.create_rfq({"line_items": ["x"]})["messages"][0]["code"] == "error.invalid_line_item"


def test_store_order_content_proof_and_cancel_paths() -> None:
    store = _store()
    checkout = store.create_checkout(_checkout_payload())
    cid = checkout["id"]
    rfq = store.create_rfq(_rfq_payload(cid))
    store.update_checkout(cid, {"print": {"selected_option_id": rfq["options"][0]["id"]}})
    completed = store.complete_checkout(cid, {"payment": {"instruments": [{"handler_id": "demo"}]}}, "https://example.test/ucp")
    order_id = completed["order"]["id"]

    assert store.submit_content("missing", "li1", {})["messages"][0]["code"] == "error.order_not_found"
    assert store.submit_content(order_id, "unknown", {})["messages"][0]["code"] == "error.line_item_not_found"
    assert store.submit_content(order_id, "li1", {})["messages"][0]["code"] == "error.content_version"

    replace_missing_ref = store.submit_content(
        order_id,
        "li1",
        {"update_method": "replace", "content_version": "v2"},
    )
    assert replace_missing_ref["messages"][0]["code"] == "error.replace_reference"

    store.submit_content(order_id, "li1", {"content_version": "v1", "artifact_id": "a1"})
    proof_id = store.get_order(order_id)["line_items"][0]["print"]["content_checks"]["proof_artifact_id"]

    assert store.approve_proof(order_id, "li1", "approved", proof_id, "v2", None)["messages"][0]["code"] == "error.content_version_mismatch"
    assert store.approve_proof(order_id, "li1", "approved", "wrong", "v1", None)["messages"][0]["code"] == "error.proof_mismatch"
    assert store.approve_proof(order_id, "li1", "maybe", proof_id, "v1", None)["messages"][0]["code"] == "error.invalid_field"

    rejected = store.approve_proof(order_id, "li1", "rejected", proof_id, "v1", "fix")
    assert rejected["printer_confirmation"]["status"] in {"pending", "confirmed"}

    approved = store.approve_proof(order_id, "li1", "approved", proof_id, "v1", None)
    assert approved["printer_confirmation"]["status"] in {"pending", "confirmed"}

    requested = store.cancel_order(order_id, "buyer")
    assert requested["cancellation"]["status"] == "requested"
    store.clock.advance(4)
    final = store.get_order(order_id)
    assert final["print"]["cancellation"]["status"] in {"accepted", "refused"}


def test_store_cancel_non_print_order_and_completed_checkout_idempotent() -> None:
    store = _store()
    checkout = store.create_checkout(_checkout_payload(print_line=False))
    cid = checkout["id"]
    completed = store.complete_checkout(
        cid,
        {"payment": {"instruments": [{"handler_id": "demo"}]}},
        "https://example.test/ucp",
    )
    oid = completed["order"]["id"]
    assert store.cancel_order(oid, None)["messages"][0]["code"] == "error.not_print_order"

    repeat = store.complete_checkout(
        cid,
        {"payment": {"instruments": [{"handler_id": "demo"}]}},
        "https://example.test/ucp",
    )
    assert repeat["order"]["id"] == oid
    assert base_ucp("success")["status"] == "success"
