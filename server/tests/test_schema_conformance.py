from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.validation import build_registry, validate_instance
from tests.conftest import request_headers

REPO_ROOT = Path(__file__).resolve().parents[2]
SCHEMA_ROOT = REPO_ROOT / "source" / "schemas" / "print"


def _read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _assert_valid(instance: dict, schema: dict, registry) -> None:
    errors = validate_instance(schema, instance, registry)
    assert not errors, errors[:3]


def _flow(client):
    checkout = client.post(
        "/ucp/checkout-sessions",
        json={
            "line_items": [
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
                }
            ]
        },
        headers=request_headers(),
    ).json()
    rfq = client.post(
        "/ucp/print/quote-requests",
        json={
            "response_mode": "immediate",
            "checkout_id": checkout["id"],
            "line_items": [
                {
                    "line_item_id": "li_flyer",
                    "item": {"id": "flyer"},
                    "selected_options": [{"id": "flyer_135gsm", "label": "135gsm gloss"}],
                    "specification": {
                        "format": "compact",
                        "compact": {
                            "copies": 1000,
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
    ).json()
    checkout2 = client.put(
        f"/ucp/checkout-sessions/{checkout['id']}",
        json={"print": {"selected_option_id": rfq["options"][0]["id"]}},
        headers=request_headers(),
    ).json()
    completed = client.post(
        f"/ucp/checkout-sessions/{checkout['id']}/complete",
        json={"payment": {"instruments": [{"id": "pi_1", "handler_id": "demo", "type": "demo"}]}},
        headers=request_headers(),
    ).json()
    order_id = completed["order"]["id"]
    content = client.post(
        f"/ucp/orders/{order_id}/print/line-items/li_flyer/content",
        json={
            "delivery_timing": "after_order",
            "update_method": "add",
            "content_version": "v1",
            "artifact_id": "art-1",
            "asset_uri": "https://cdn.example.com/art-1.pdf",
        },
        headers=request_headers(),
    ).json()
    order = client.get(f"/ucp/orders/{order_id}", headers=request_headers(include_idempotency=False)).json()
    return checkout2, rfq, completed, content, order


def test_responses_validate_against_print_and_ucp_schemas(client) -> None:
    try:
        registry = build_registry(REPO_ROOT)
    except RuntimeError as exc:
        pytest.skip(str(exc))

    print_schema = _read_json(SCHEMA_ROOT / "print.json")
    quote_request_schema = _read_json(SCHEMA_ROOT / "types" / "quote_request.json")
    order_print_state_schema = _read_json(SCHEMA_ROOT / "types" / "order_print_state.json")

    checkout_selected, rfq, checkout_completed, print_state, order = _flow(client)

    checkout_schema = {"$ref": f"{print_schema['$id']}#/$defs/dev.ucp.shopping.checkout"}
    order_schema = {"$ref": f"{print_schema['$id']}#/$defs/dev.ucp.shopping.order"}
    rfq_schema = {"$ref": f"{quote_request_schema['$id']}#/$defs/quote_request_response"}

    _assert_valid(checkout_selected, checkout_schema, registry)
    _assert_valid(checkout_completed, checkout_schema, registry)
    _assert_valid(rfq, rfq_schema, registry)
    _assert_valid(print_state, order_print_state_schema, registry)
    _assert_valid(order, order_schema, registry)


def test_discovery_validates_against_business_profile_schema(client) -> None:
    try:
        registry = build_registry(REPO_ROOT)
    except RuntimeError as exc:
        pytest.skip(str(exc))

    discovery = client.get("/.well-known/ucp").json()
    profile_schema = {"$ref": "https://ucp.dev/2026-08-25/schemas/profile.json#/$defs/business_schema"}
    _assert_valid(discovery, profile_schema, registry)