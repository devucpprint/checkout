from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from tests.conftest import print_headers


def _create_checkout(client: TestClient) -> dict:
    payload = {
        "line_items": [
            {
                "id": "li_flyer",
                "item": {"id": "flyer"},
                "quantity": 2,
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
    response = client.post("/ucp/checkouts", json=payload)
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
    response = client.post("/ucp/print/quote-requests", json=payload, headers=print_headers())
    assert response.status_code == 201
    return response.json()


def test_rest_end_to_end_to_production_complete(client: TestClient) -> None:
    checkout = _create_checkout(client)
    rfq = _create_rfq(client, checkout["id"], copies=1000)

    selected_option_id = rfq["options"][0]["id"]
    update_response = client.post(
        f"/ucp/checkouts/{checkout['id']}",
        json={"print": {"selected_option_id": selected_option_id}},
    )
    updated_checkout = update_response.json()
    assert updated_checkout["status"] == "ready_for_complete"

    complete_response = client.post(
        f"/ucp/checkouts/{checkout['id']}/complete",
        json={"payment": {"instruments": [{"id": "pi_1", "handler_id": "demo", "type": "demo"}]}} ,
    )
    completed_checkout = complete_response.json()
    assert completed_checkout["status"] == "completed"
    order_id = completed_checkout["order"]["id"]

    content_response = client.post(
        f"/ucp/orders/{order_id}/print/line-items/li_flyer/content",
        json={
            "delivery_timing": "after_order",
            "update_method": "add",
            "content_version": "v1",
            "artifact_id": "art-1",
            "asset_uri": "https://cdn.example.com/art-1.pdf",
        },
        headers=print_headers(),
    )
    assert content_response.status_code == 200

    order_response = client.get(f"/ucp/orders/{order_id}")
    order = order_response.json()
    proof_id = order["line_items"][0]["print"]["content_checks"]["proof_artifact_id"]

    proof_response = client.post(
        f"/ucp/orders/{order_id}/print/line-items/li_flyer/proof-approvals",
        json={
            "approval_status": "approved",
            "proof_artifact_id": proof_id,
            "content_version": "v1",
        },
        headers=print_headers(),
    )
    assert proof_response.status_code == 200

    client.app.state.store.clock.advance(30)
    final_order_response = client.get(f"/ucp/orders/{order_id}")
    final_order = final_order_response.json()
    assert final_order["line_items"][0]["status"] == "fulfilled"
    assert final_order["print"]["production"]["milestones"][-1]["status"] == "completed"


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
        headers=print_headers(),
    )
    body = response.json()
    assert response.status_code == 200
    assert body["ucp"]["status"] == "error"


def test_idempotency_on_create_quote_request(client: TestClient) -> None:
    checkout = _create_checkout(client)
    idem = str(uuid4())
    headers = {
        "Request-Id": str(uuid4()),
        "Idempotency-Key": idem,
        "UCP-Agent": 'profile="https://platform.example/.well-known/ucp"',
    }
    payload = {
        "response_mode": "immediate",
        "checkout_id": checkout["id"],
        "line_items": [
            {
                "line_item_id": "li_flyer",
                "item": {"id": "flyer"},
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
    }
    first = client.post("/ucp/print/quote-requests", json=payload, headers=headers)
    second = client.post("/ucp/print/quote-requests", json=payload, headers=headers)
    assert first.json()["id"] == second.json()["id"]


def test_cancellation_flow(client: TestClient) -> None:
    checkout = _create_checkout(client)
    rfq = _create_rfq(client, checkout["id"])
    client.post(f"/ucp/checkouts/{checkout['id']}", json={"print": {"selected_option_id": rfq['options'][0]['id']}})
    complete = client.post(
        f"/ucp/checkouts/{checkout['id']}/complete",
        json={"payment": {"instruments": [{"id": "pi_1", "handler_id": "demo", "type": "demo"}]}},
    ).json()
    order_id = complete["order"]["id"]

    cancel_response = client.post(
        f"/ucp/orders/{order_id}/print/cancellation",
        json={"reason": "buyer changed mind"},
        headers=print_headers(),
    )
    cancellation = cancel_response.json()["cancellation"]
    assert cancellation["status"] == "accepted"