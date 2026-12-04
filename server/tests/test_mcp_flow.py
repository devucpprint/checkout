from __future__ import annotations

from tests.conftest import mcp_meta


def _rpc(client, method: str, params: dict | None = None, request_id: int = 1):
    payload = {"jsonrpc": "2.0", "id": request_id, "method": method}
    if params is not None:
        payload["params"] = params
    response = client.post("/ucp/mcp", json=payload)
    assert response.status_code == 200
    return response.json()


def test_mcp_flow_and_response_shape(client) -> None:
    init = _rpc(
        client,
        "initialize",
        {
            "protocolVersion": "2025-06-18",
            "capabilities": {"tools": {}},
            "clientInfo": {"name": "pytest", "version": "1.0"},
        },
    )
    assert init["result"]["protocolVersion"] == "2025-06-18"

    tools = _rpc(client, "tools/list")
    entries = {tool["name"]: tool for tool in tools["result"]["tools"]}
    assert "create_quote_request" in entries
    assert "inputSchema" in entries["create_quote_request"]
    assert "cancel_checkout" in entries

    checkout = _rpc(
        client,
        "tools/call",
        {
            "name": "create_checkout",
            "arguments": {
                "meta": mcp_meta(),
                "checkout": {
                    "line_items": [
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
                        }
                    ]
                },
            },
        },
    )
    structured_checkout = checkout["result"]["structuredContent"]
    checkout_id = structured_checkout["id"]

    rfq = _rpc(
        client,
        "tools/call",
        {
            "name": "create_quote_request",
            "arguments": {
                "meta": mcp_meta(),
                "quote_request": {
                    "response_mode": "immediate",
                    "checkout_id": checkout_id,
                    "line_items": [
                        {
                            "line_item_id": "li_cards",
                            "item": {"id": "business_cards"},
                            "selected_options": [{"id": "cards_16pt", "label": "16pt matte"}],
                            "specification": {
                                "format": "compact",
                                "compact": {
                                    "copies": 100,
                                    "dimensions_mm": {"width": 89, "height": 51},
                                    "pages": 2,
                                    "media": "cardstock_16pt",
                                    "color": {"mode": "cmyk"},
                                },
                            },
                        }
                    ],
                },
            },
        },
    )
    assert rfq["result"]["structuredContent"]["status"] == "quoted"


def test_mcp_unknown_tool_returns_ucp_error_envelope(client) -> None:
    result = _rpc(
        client,
        "tools/call",
        {
            "name": "does_not_exist",
            "arguments": {"meta": mcp_meta(include_idempotency=False)},
        },
    )
    payload = result["result"]["structuredContent"]
    assert payload["ucp"]["status"] == "error"
    assert result["result"]["isError"] is True


def test_mcp_notification_returns_no_content(client) -> None:
    response = client.post(
        "/ucp/mcp",
        json={
            "jsonrpc": "2.0",
            "method": "tools/call",
            "params": {
                "name": "create_checkout",
                "arguments": {"meta": mcp_meta(), "checkout": {"line_items": []}},
            },
        },
    )
    assert response.status_code == 204