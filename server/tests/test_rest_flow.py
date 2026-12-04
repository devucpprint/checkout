from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from app.catalog import CatalogProduct, CatalogVariant
from tests.conftest import request_headers


def _create_checkout(client: TestClient, *, quantity: int = 2, line_items: list[dict] | None = None) -> dict:
    payload = {
        "line_items": line_items
        or [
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


def _create_rfq(client: TestClient, checkout_id: str, copies: int = 100, line_items: list[dict] | None = None) -> dict:
    payload = {
        "response_mode": "immediate",
        "checkout_id": checkout_id,
        "line_items": line_items
        or [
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


def _select_first_quote_option(client: TestClient, checkout_id: str, rfq: dict) -> dict:
    response = client.put(
        f"/ucp/checkout-sessions/{checkout_id}",
        json={"print": {"selected_option_id": rfq["options"][0]["id"]}},
        headers=request_headers(),
    )
    assert response.status_code == 200
    return response.json()


def _complete_checkout(client: TestClient, checkout_id: str, *, idempotency_key: str | None = None) -> dict:
    headers = request_headers()
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key
    response = client.post(
        f"/ucp/checkout-sessions/{checkout_id}/complete",
        json={"payment": {"instruments": [{"id": "pi_1", "handler_id": "demo", "type": "demo"}]}},
        headers=headers,
    )
    assert response.status_code == 200
    return response.json()


def _submit_content_and_approve(client: TestClient, order_id: str, *, content_version: str = "v1") -> dict:
    client.post(
        f"/ucp/orders/{order_id}/print/line-items/li_flyer/content",
        json={
            "delivery_timing": "after_order",
            "update_method": "add",
            "content_version": content_version,
            "artifact_id": "art-1",
            "asset_uri": "https://cdn.example.com/art-1.pdf",
        },
        headers=request_headers(),
    )

    order = client.get(f"/ucp/orders/{order_id}", headers=request_headers(include_idempotency=False)).json()
    proof_id = order["line_items"][0]["print"]["content_checks"]["proof_artifact_id"]

    client.post(
        f"/ucp/orders/{order_id}/print/line-items/li_flyer/proof-approvals",
        json={"approval_status": "approved", "proof_artifact_id": proof_id, "content_version": content_version},
        headers=request_headers(),
    )
    return proof_id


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
    updated_checkout = _select_first_quote_option(client, checkout["id"], rfq)
    assert updated_checkout["status"] == "ready_for_complete"

    completed_checkout = _complete_checkout(client, checkout["id"])
    order_id = completed_checkout["order"]["id"]

    _submit_content_and_approve(client, order_id)

    client.app.state.store.clock.advance(30)
    final_order = client.get(f"/ucp/orders/{order_id}", headers=request_headers(include_idempotency=False)).json()
    assert final_order["line_items"][0]["status"] == "fulfilled"
    assert final_order["print"]["production"]["milestones"][-1]["status"] == "completed"


def test_checkout_lifecycle_rejects_update_complete_rfq_when_closed(client: TestClient) -> None:
    checkout = _create_checkout(client)
    rfq = _create_rfq(client, checkout["id"])
    _select_first_quote_option(client, checkout["id"], rfq)

    canceled = client.post(f"/ucp/checkout-sessions/{checkout['id']}/cancel", headers=request_headers()).json()
    assert canceled["status"] == "canceled"

    update_on_canceled = client.put(
        f"/ucp/checkout-sessions/{checkout['id']}",
        json={"print": {"selected_option_id": rfq["options"][0]["id"]}},
        headers=request_headers(),
    ).json()
    assert update_on_canceled["messages"][0]["code"] == "error.checkout_canceled"

    complete_on_canceled = _complete_checkout(client, checkout["id"])
    assert complete_on_canceled["messages"][0]["code"] == "error.checkout_canceled"

    rfq_on_canceled = client.post(
        "/ucp/print/quote-requests",
        json={"response_mode": "immediate", "checkout_id": checkout["id"], "line_items": rfq["line_items"]},
        headers=request_headers(),
    ).json()
    assert rfq_on_canceled["messages"][0]["code"] == "error.checkout_canceled"
    assert len(client.app.state.store.orders) == 0

    checkout2 = _create_checkout(client)
    rfq2 = _create_rfq(client, checkout2["id"])
    _select_first_quote_option(client, checkout2["id"], rfq2)
    first_complete = _complete_checkout(client, checkout2["id"])
    order_id = first_complete["order"]["id"]

    update_on_completed = client.put(
        f"/ucp/checkout-sessions/{checkout2['id']}",
        json={"print": {"selected_option_id": rfq2["options"][0]["id"]}},
        headers=request_headers(),
    ).json()
    assert update_on_completed["messages"][0]["code"] == "error.checkout_completed"

    rfq_on_completed = client.post(
        "/ucp/print/quote-requests",
        json={"response_mode": "immediate", "checkout_id": checkout2["id"], "line_items": rfq2["line_items"]},
        headers=request_headers(),
    ).json()
    assert rfq_on_completed["messages"][0]["code"] == "error.checkout_completed"

    second_complete = _complete_checkout(client, checkout2["id"])
    assert second_complete["order"]["id"] == order_id
    assert len(client.app.state.store.orders) == 1


def test_partial_rfq_prevents_checkout_completion(client: TestClient) -> None:
    checkout = _create_checkout(
        client,
        line_items=[
            {
                "id": "li_flyer",
                "item": {"id": "flyer"},
                "quantity": 1,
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
            },
            {
                "id": "li_cards",
                "item": {"id": "business_cards"},
                "quantity": 1,
                "print": {
                    "specification": {
                        "format": "compact",
                        "compact": {
                            "copies": 100,
                            "dimensions_mm": {"width": 89, "height": 51},
                            "pages": 2,
                            "media": "cardstock_16pt",
                            "color": {"mode": "cmyk"},
                        },
                    }
                },
            },
        ],
    )

    rfq = _create_rfq(
        client,
        checkout["id"],
        line_items=[
            {
                "line_item_id": "li_flyer",
                "item": {"id": "flyer"},
                "selected_options": [{"id": "flyer_135gsm", "label": "135gsm gloss"}],
                "specification": {
                    "format": "compact",
                    "compact": {
                        "copies": 100,
                        "dimensions_mm": {"width": 148, "height": 210},
                        "pages": 2,
                        "media": "coated_135gsm",
                        "color": {"mode": "cmyk"},
                    },
                },
            }
        ],
    )

    _select_first_quote_option(client, checkout["id"], rfq)
    completion = _complete_checkout(client, checkout["id"])
    assert completion["ucp"]["status"] == "error"
    assert completion["messages"][0]["code"] == "error.quote_not_selected"
    assert len(client.app.state.store.orders) == 0


def test_proof_approval_checks_content_version_and_status(client: TestClient) -> None:
    checkout = _create_checkout(client)
    rfq = _create_rfq(client, checkout["id"])
    _select_first_quote_option(client, checkout["id"], rfq)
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

    invalid_status = client.post(
        f"/ucp/orders/{order_id}/print/line-items/li_flyer/proof-approvals",
        json={"approval_status": "maybe", "proof_artifact_id": proof_id, "content_version": "v1"},
        headers=request_headers(),
    ).json()
    assert invalid_status["messages"][0]["code"] == "error.invalid_field"


def test_complete_checkout_handler_validation_and_idempotency(client: TestClient) -> None:
    checkout = _create_checkout(client)
    rfq = _create_rfq(client, checkout["id"])
    _select_first_quote_option(client, checkout["id"], rfq)

    bad = client.post(
        f"/ucp/checkout-sessions/{checkout['id']}/complete",
        json={"payment": {"instruments": [{"id": "pi_1", "handler_id": "wrong", "type": "demo"}]}},
        headers=request_headers(),
    ).json()
    assert bad["ucp"]["status"] == "error"

    idem = str(uuid4())
    first = _complete_checkout(client, checkout["id"], idempotency_key=idem)
    second = _complete_checkout(client, checkout["id"], idempotency_key=idem)
    assert first["order"]["id"] == second["order"]["id"]


def test_order_cancellation_refused_after_production_complete(client: TestClient) -> None:
    checkout = _create_checkout(client)
    rfq = _create_rfq(client, checkout["id"])
    _select_first_quote_option(client, checkout["id"], rfq)
    complete = _complete_checkout(client, checkout["id"])
    order_id = complete["order"]["id"]

    _submit_content_and_approve(client, order_id)
    client.app.state.store.clock.advance(30)
    done = client.get(f"/ucp/orders/{order_id}", headers=request_headers(include_idempotency=False)).json()
    assert done["print"]["production"]["milestones"][-1]["status"] == "completed"

    requested = client.post(
        f"/ucp/orders/{order_id}/print/cancellation",
        json={"reason": "buyer changed mind"},
        headers=request_headers(),
    ).json()
    assert requested["cancellation"]["status"] == "requested"

    client.app.state.store.clock.advance(4)
    refreshed = client.get(f"/ucp/orders/{order_id}", headers=request_headers(include_idempotency=False)).json()
    assert refreshed["print"]["cancellation"]["status"] == "refused"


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


def test_header_validation_errors(client: TestClient) -> None:
    response = client.get("/ucp/checkout-sessions/chk_missing", headers={"UCP-Agent": "profile=\"https://p.example\""})
    assert response.status_code == 400

    response = client.post(
        "/ucp/checkout-sessions",
        json={"line_items": []},
        headers={"Request-Id": str(uuid4()), "UCP-Agent": "profile=\"https://p.example\""},
    )
    assert response.status_code == 400

    response = client.get(
        "/ucp/checkout-sessions/chk_missing",
        headers={"Request-Id": "not-a-uuid", "UCP-Agent": "profile=\"https://p.example\""},
    )
    assert response.status_code == 400


def test_malformed_rest_body_returns_400(client: TestClient) -> None:
    headers = request_headers()
    headers["Content-Type"] = "application/json"
    response = client.post("/ucp/checkout-sessions", data="{", headers=headers)
    assert response.status_code == 400


def test_unexpected_error_returns_generic_500(client: TestClient) -> None:
    original = client.app.state.store.create_checkout

    def boom(payload):
        raise RuntimeError("sensitive internals")

    client.app.state.store.create_checkout = boom
    response = client.post("/ucp/checkout-sessions", json={"line_items": []}, headers=request_headers())
    assert response.status_code == 500
    assert response.json() == {"error": "Internal server error"}

    client.app.state.store.create_checkout = original


def test_get_not_found_business_errors(client: TestClient) -> None:
    checkout = client.get('/ucp/checkout-sessions/chk_missing', headers=request_headers(include_idempotency=False)).json()
    assert checkout['messages'][0]['code'] == 'error.checkout_not_found'

    order = client.get('/ucp/orders/ord_missing', headers=request_headers(include_idempotency=False)).json()
    assert order['messages'][0]['code'] == 'error.order_not_found'

    rfq = client.get('/ucp/print/quote-requests/rfq_missing', headers=request_headers(include_idempotency=False)).json()
    assert rfq['messages'][0]['code'] == 'error.rfq_not_found'


def test_complete_checkout_requires_selected_quote_and_payment(client: TestClient) -> None:
    checkout = _create_checkout(client)

    missing_payment = client.post(
        f"/ucp/checkout-sessions/{checkout['id']}/complete",
        json={},
        headers=request_headers(),
    ).json()
    assert missing_payment['messages'][0]['code'] == 'error.payment_missing'

    no_quote = _complete_checkout(client, checkout['id'])
    assert no_quote['messages'][0]['code'] == 'error.quote_not_selected'


def test_cancel_completed_checkout_is_rejected(client: TestClient) -> None:
    checkout = _create_checkout(client)
    rfq = _create_rfq(client, checkout['id'])
    _select_first_quote_option(client, checkout['id'], rfq)
    _complete_checkout(client, checkout['id'])

    canceled = client.post(f"/ucp/checkout-sessions/{checkout['id']}/cancel", headers=request_headers()).json()
    assert canceled['messages'][0]['code'] == 'error.checkout_completed'


def test_rfq_validation_error_paths(client: TestClient) -> None:
    checkout = _create_checkout(client)

    empty = client.post('/ucp/print/quote-requests', json={'checkout_id': checkout['id']}, headers=request_headers()).json()
    assert empty['messages'][0]['code'] == 'error.empty_rfq'

    invalid_line = client.post(
        '/ucp/print/quote-requests',
        json={'checkout_id': checkout['id'], 'line_items': ['bad']},
        headers=request_headers(),
    ).json()
    assert invalid_line['messages'][0]['code'] == 'error.invalid_line_item'

    unsupported = client.post(
        '/ucp/print/quote-requests',
        json={
            'checkout_id': checkout['id'],
            'line_items': [
                {'line_item_id': 'li_flyer', 'item': {'id': 'flyer'}, 'specification': {'format': 'extended', 'compact': {'copies': 100}}}
            ],
        },
        headers=request_headers(),
    ).json()
    assert unsupported['messages'][0]['code'] == 'error.unsupported_spec'

    invalid_copies = client.post(
        '/ucp/print/quote-requests',
        json={
            'checkout_id': checkout['id'],
            'line_items': [
                {'line_item_id': 'li_flyer', 'item': {'id': 'flyer'}, 'specification': {'format': 'compact', 'compact': {'copies': 'abc'}}}
            ],
        },
        headers=request_headers(),
    ).json()
    assert invalid_copies['messages'][0]['code'] == 'error.invalid_copies'

    missing_line = client.post(
        '/ucp/print/quote-requests',
        json={
            'checkout_id': checkout['id'],
            'line_items': [
                {'line_item_id': 'li_unknown', 'item': {'id': 'flyer'}, 'specification': {'format': 'compact', 'compact': {'copies': 100}}}
            ],
        },
        headers=request_headers(),
    ).json()
    assert missing_line['messages'][0]['code'] == 'error.line_item_not_found'

    unknown_option = client.post(
        '/ucp/print/quote-requests',
        json={
            'checkout_id': checkout['id'],
            'line_items': [
                {
                    'line_item_id': 'li_flyer',
                    'item': {'id': 'flyer'},
                    'selected_options': [{'id': 'missing_opt'}],
                    'specification': {'format': 'compact', 'compact': {'copies': 100}},
                }
            ],
        },
        headers=request_headers(),
    ).json()
    assert unknown_option['messages'][0]['code'] == 'error.option_not_found'


def test_submit_content_replace_requires_reference(client: TestClient) -> None:
    checkout = _create_checkout(client)
    rfq = _create_rfq(client, checkout['id'])
    _select_first_quote_option(client, checkout['id'], rfq)
    completed = _complete_checkout(client, checkout['id'])
    order_id = completed['order']['id']

    replace = client.post(
        f'/ucp/orders/{order_id}/print/line-items/li_flyer/content',
        json={'update_method': 'replace', 'content_version': 'v2', 'artifact_id': 'art-2', 'asset_uri': 'https://cdn.example.com/art-2.pdf'},
        headers=request_headers(),
    ).json()
    assert replace['messages'][0]['code'] == 'error.replace_reference'


def test_order_level_error_paths(client: TestClient) -> None:
    missing_content = client.post(
        '/ucp/orders/ord_missing/print/line-items/li_flyer/content',
        json={'content_version': 'v1'},
        headers=request_headers(),
    ).json()
    assert missing_content['messages'][0]['code'] == 'error.order_not_found'

    missing_proof = client.post(
        '/ucp/orders/ord_missing/print/line-items/li_flyer/proof-approvals',
        json={'approval_status': 'approved', 'proof_artifact_id': 'proof', 'content_version': 'v1'},
        headers=request_headers(),
    ).json()
    assert missing_proof['messages'][0]['code'] == 'error.order_not_found'

    missing_cancel = client.post('/ucp/orders/ord_missing/print/cancellation', json={}, headers=request_headers()).json()
    assert missing_cancel['messages'][0]['code'] == 'error.order_not_found'


def test_create_checkout_rejects_non_object_print_field(client: TestClient) -> None:
    response = client.post(
        "/ucp/checkout-sessions",
        json={"line_items": [{"id": "li1", "item": {"id": "flyer"}, "quantity": 1, "print": "x"}]},
        headers=request_headers(),
    ).json()
    assert response["ucp"]["status"] == "error"
    assert response["messages"][0]["code"] == "error.invalid_field"


def test_update_checkout_rejects_non_object_print_payload(client: TestClient) -> None:
    checkout = _create_checkout(client)
    response = client.put(
        f"/ucp/checkout-sessions/{checkout['id']}",
        json={"print": "x"},
        headers=request_headers(),
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["ucp"]["status"] == "error"
    assert payload["messages"][0]["code"] == "error.invalid_field"


def test_update_checkout_partial_quote_keeps_incomplete(client: TestClient) -> None:
    checkout = _create_checkout(
        client,
        line_items=[
            {
                "id": "li_flyer",
                "item": {"id": "flyer"},
                "quantity": 1,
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
            },
            {
                "id": "li_cards",
                "item": {"id": "business_cards"},
                "quantity": 1,
                "print": {
                    "specification": {
                        "format": "compact",
                        "compact": {
                            "copies": 100,
                            "dimensions_mm": {"width": 89, "height": 51},
                            "pages": 2,
                            "media": "cardstock_16pt",
                            "color": {"mode": "cmyk"},
                        },
                    }
                },
            },
        ],
    )

    rfq = _create_rfq(
        client,
        checkout["id"],
        line_items=[
            {
                "line_item_id": "li_flyer",
                "item": {"id": "flyer"},
                "selected_options": [{"id": "flyer_135gsm", "label": "135gsm gloss"}],
                "specification": {
                    "format": "compact",
                    "compact": {
                        "copies": 100,
                        "dimensions_mm": {"width": 148, "height": 210},
                        "pages": 2,
                        "media": "coated_135gsm",
                        "color": {"mode": "cmyk"},
                    },
                },
            }
        ],
    )

    updated = _select_first_quote_option(client, checkout["id"], rfq)
    assert updated["status"] == "incomplete"


def test_complete_checkout_quote_not_binding_and_expired(client: TestClient) -> None:
    checkout = _create_checkout(client)
    rfq = _create_rfq(client, checkout["id"])
    _select_first_quote_option(client, checkout["id"], rfq)

    state = client.app.state.store.get_checkout(checkout["id"])
    state["print"]["selected_option"]["binding"] = False
    not_binding = _complete_checkout(client, checkout["id"])
    assert not_binding["messages"][0]["code"] == "error.quote_not_binding"

    state["print"]["selected_option"]["binding"] = True
    state["print"]["selected_option"]["expires_at"] = "2000-01-01T00:00:00Z"
    expired = _complete_checkout(client, checkout["id"])
    assert expired["messages"][0]["code"] == "error.quote_expired"


def test_update_and_complete_checkout_not_found(client: TestClient) -> None:
    update = client.put(
        "/ucp/checkout-sessions/chk_missing",
        json={"print": {"selected_option_id": "qopt_x"}},
        headers=request_headers(),
    ).json()
    assert update["messages"][0]["code"] == "error.checkout_not_found"

    complete = client.post(
        "/ucp/checkout-sessions/chk_missing/complete",
        json={"payment": {"instruments": [{"id": "pi_1", "handler_id": "demo", "type": "demo"}]}},
        headers=request_headers(),
    ).json()
    assert complete["messages"][0]["code"] == "error.checkout_not_found"
