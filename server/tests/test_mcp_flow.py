from __future__ import annotations


def _rpc(client, method: str, params: dict | None = None, request_id: int = 1):
    payload = {"jsonrpc": "2.0", "id": request_id, "method": method}
    if params is not None:
        payload["params"] = params
    response = client.post("/ucp/mcp", json=payload)
    assert response.status_code == 200
    return response.json()


def test_mcp_flow(client) -> None:
    init = _rpc(client, "initialize")
    assert init["result"]["serverInfo"]["name"] == "ucp-print-demo"

    tools = _rpc(client, "tools/list")
    names = {tool["name"] for tool in tools["result"]["tools"]}
    assert "create_quote_request" in names

    checkout = _rpc(
        client,
        "tools/call",
        {
            "name": "create_checkout",
            "arguments": {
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
                }
            },
        },
    )
    checkout_id = checkout["result"]["id"]

    rfq = _rpc(
        client,
        "tools/call",
        {
            "name": "create_quote_request",
            "arguments": {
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
                }
            },
        },
    )
    assert rfq["result"]["status"] == "quoted"