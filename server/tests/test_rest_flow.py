from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from app.catalog import CatalogProduct, CatalogVariant
from tests.conftest import request_headers


def _create_checkout(client: TestClient, *, quantity: int = 2) -> dict:
    payload = {
        "line_items": [
            {
                "id": "li_flyer",
                "item": {"id": "flyer"},
                "quantity": quantity,
                "print": {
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
                },
            }
        ]
    }
    response = client.post("/ucp/checkout-sessions", json=payload, headers=request_headers())
    assert response.status_code == 201
    return response.json()


def _create_rfq(client: TestClient, checkout_id: str, copies: int = 100) -> dict:
    payload = {
        "response_mode": "immediate",
        "checkout_id": checkout_id,
        "line_items": [
            {
                "line_item_id": "li_flyer",
                "item": {"id": "flyer"},
                "selected_options": [{"id": "flyer_135gsm", "label": "135gsm gloss"}],
                "specification": {
                    "format": "compact",
                    "compact": {
                        "copies": copies,
                        "dimensions_mm": {"width": 148, "height": 210},
                        "pages": 2,
                        "media": "coated_135gsm",
                        "color": {"mode": "cmyk"},
                    },
                },
            }
        ],
    }
    response = client.post("/ucp/print/quote-requests", json=payload, headers=request_headers())
    assert response.status_code == 201
    return response.json()


def _complete_checkout(client: TestClient, checkout_id: str, *, idempotency_key: str | None = None) -> dict:
    headers = request_headers()
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    response = client.post(
        f"/ucp/checkout-sessions/{checkout_id}/complete",
        json={"payment": {"instruments": [{"id": "pi_1", "handler_id": "demo", "type": "demo"}]}} ,
        headers=headers,
    )
    return response.json()


def test_selecting_express_quote_rewrites_checkout_and_order_prices(client: TestClient) -> None:
    checkout = _create_checkout(client, quantity=2)
    rfq = _create_rfq(client, checkout["id"], copies=3000)

    express = next(option for option in rfq["options"] if option["title"] == "Express")
    update = client.put(
        f"/ucp/checkout-sessions/{checkout['id']}",
        json={"print": {"selected_option_id": express["id"]}},
        headers=request_headers(),
    ).json()

    express_line = express["line_items"][0]
    checkout_line = update["line_items"][0]
    assert checkout_line["item"]["price"] == express_line["item"]["price"]
    assert checkout_line["totals"] == express_line["totals"]

    completed = _complete_checkout(client, checkout["id"])
    order = client.get(f"/ucp/orders/{completed['order']['id']}", headers=request_headers(include_idempotency=False)).json()
    assert order["line_items"][0]["item"]["price"] == express_line["item"]["price"]
    assert order["line_items"][0]["totals"] == express_line["totals"]


def test_rest_end_to_end_to_production_complete(client: TestClient) -> None:
    checkout = _create_checkout(client)
    rfq = _create_rfq(client, checkout["id"], copies=1000)

    selected_option_id = rfq["options"][0]["id"]
    updated_checkout = client.put(
        f"/ucp/checkout-sessions/{checkout['id']}",
        json={"print": {"selected_option_id": selected_option_id}},
        headers=request_headers(),
    ).json()
    assert updated_checkout["status"] == "ready_for_complete"

    completed_checkout = _complete_checkout(client, checkout["id"])
    assert completed_checkout["status"] == "completed"
    order_id = completed_checkout["order"]["id"]

    client.post(
        f"/ucp/orders/{order_id}/print/line-items/li_flyer/content",
        json={
            "delivery_timing": "after_order",
            "update_method": "add",
            "content_version": "v1",
            "artifact_id": "art-1",
            "asset_uri": "https://cdn.example.com/art-1.pdf",
        },
        headers=request_headers(),
    )

    order = client.get(f"/ucp/orders/{order_id}", headers=request_headers(include_idempotency=False)).json()
    proof_id = order["line_items"][0]["print"]["content_checks"]["proof_artifact_id"]

    client.post(
        f"/ucp/orders/{order_id}/print/line-items/li_flyer/proof-approvals",
        json={"approval_status": "approved", "proof_artifact_id": proof_id, "content_version": "v1"},
        headers=request_headers(),
    )

    client.app.state.store.clock.advance(30)
    final_order = client.get(f"/ucp/orders/{order_id}", headers=request_headers(include_idempotency=False)).json()
    assert final_order["line_items"][0]["status"] == "fulfilled"
    assert final_order["print"]["production"]["milestones"][-1]["status"] == "completed"


def test_proof_approval_checks_content_version(client: TestClient) -> None:
    checkout = _create_checkout(client)
    rfq = _create_rfq(client, checkout["id"])
    client.put(
        f"/ucp/checkout-sessions/{checkout['id']}",
        json={"print": {"selected_option_id": rfq["options"][0]["id"]}},
        headers=request_headers(),
    )
    complete = _complete_checkout(client, checkout["id"])
    order_id = complete["order"]["id"]

    client.post(
        f"/ucp/orders/{order_id}/print/line-items/li_flyer/content",
        json={"delivery_timing": "after_order", "update_method": "add", "content_version": "v1", "artifact_id": "art-1", "asset_uri": "https://cdn.example.com/art-1.pdf"},
        headers=request_headers(),
    )
    order = client.get(f"/ucp/orders/{order_id}", headers=request_headers(include_idempotency=False)).json()
    proof_id = order["line_items"][0]["print"]["content_checks"]["proof_artifact_id"]

    mismatch = client.post(
        f"/ucp/orders/{order_id}/print/line-items/li_flyer/proof-approvals",
        json={"approval_status": "approved", "proof_artifact_id": proof_id, "content_version": "v2"},
        headers=request_headers(),
    ).json()
    assert mismatch["ucp"]["status"] == "error"


def test_complete_checkout_handler_validation_and_idempotency(client: TestClient) -> None:
    checkout = _create_checkout(client)
    rfq = _create_rfq(client, checkout["id"])
    client.put(
        f"/ucp/checkout-sessions/{checkout['id']}",
        json={"print": {"selected_option_id": rfq["options"][0]["id"]}},
        headers=request_headers(),
    )

    bad = client.post(
        f"/ucp/checkout-sessions/{checkout['id']}/complete",
        json={"payment": {"instruments": [{"id": "pi_1", "handler_id": "wrong", "type": "demo"}]}} ,
        headers=request_headers(),
    ).json()
    assert bad["ucp"]["status"] == "error"

    idem = str(uuid4())
    first = _complete_checkout(client, checkout["id"], idempotency_key=idem)
    second = _complete_checkout(client, checkout["id"], idempotency_key=idem)
    assert first["order"]["id"] == second["order"]["id"]


def test_order_cancellation_goes_through_requested_state(client: TestClient) -> None:
    checkout = _create_checkout(client)
    rfq = _create_rfq(client, checkout["id"])
    client.put(
        f"/ucp/checkout-sessions/{checkout['id']}",
        json={"print": {"selected_option_id": rfq["options"][0]["id"]}},
        headers=request_headers(),
    )
    complete = _complete_checkout(client, checkout["id"])
    order_id = complete["order"]["id"]

    cancellation = client.post(
        f"/ucp/orders/{order_id}/print/cancellation",
        json={"reason": "buyer changed mind"},
        headers=request_headers(),
    ).json()["cancellation"]
    assert cancellation["status"] == "requested"

    client.app.state.store.clock.advance(4)
    refreshed = client.get(f"/ucp/orders/{order_id}", headers=request_headers(include_idempotency=False)).json()
    assert refreshed["print"]["cancellation"]["status"] in {"accepted", "refused"}


def test_rejects_invalid_copies_business_error(client: TestClient) -> None:
    checkout = _create_checkout(client)
    response = client.post(
        "/ucp/print/quote-requests",
        json={
            "response_mode": "immediate",
            "checkout_id": checkout["id"],
            "line_items": [
                {
                    "line_item_id": "li_flyer",
                    "item": {"id": "flyer"},
                    "specification": {
                        "format": "compact",
                        "compact": {
                            "copies": 1500,
                            "dimensions_mm": {"width": 148, "height": 210},
                            "pages": 2,
                            "media": "coated_135gsm",
                            "color": {"mode": "cmyk"},
                        },
                    },
                }
            ],
        },
        headers=request_headers(),
    )
    assert response.json()["ucp"]["status"] == "error"


def test_rejects_mixed_currency_checkout(client: TestClient) -> None:
    usd_variant = CatalogVariant(
        product_id="usd_booklet",
        product_title="USD Booklet",
        description="Mixed currency product",
        option_id="usd_opt",
        option_label="usd",
        width_mm=100,
        height_mm=200,
        pages=4,
        media="text",
        color="cmyk",
        price_1=100,
        price_100=1000,
        price_1000=10000,
        currency="USD",
    )
    client.app.state.store.catalog.products["usd_booklet"] = CatalogProduct(
        product_id="usd_booklet",
        product_title="USD Booklet",
        description="Mixed currency product",
        variants={"usd_opt": usd_variant},
    )

    response = client.post(
        "/ucp/checkout-sessions",
        json={
            "line_items": [
                {"id": "li_eur", "item": {"id": "flyer"}, "quantity": 1},
                {"id": "li_usd", "item": {"id": "usd_booklet"}, "quantity": 1},
            ]
        },
        headers=request_headers(),
    ).json()
    assert response["ucp"]["status"] == "error"


def test_malformed_rest_body_returns_400(client: TestClient) -> None:
    headers = request_headers()
    headers["Content-Type"] = "application/json"
    response = client.post("/ucp/checkout-sessions", data="{", headers=headers)
    assert response.status_code == 400