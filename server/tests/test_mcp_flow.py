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

    ping = _rpc(client, "ping")
    assert ping["result"] == {}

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


def test_mcp_notification_tools_call_does_not_execute(client) -> None:
    before = len(client.app.state.store.checkouts)
    response = client.post(
        "/ucp/mcp",
        json={
            "jsonrpc": "2.0",
            "method": "tools/call",
            "params": {
                "name": "create_checkout",
                "arguments": {
                    "meta": mcp_meta(),
                    "checkout": {"line_items": [{"id": "li1", "item": {"id": "flyer"}, "quantity": 1}]},
                },
            },
        },
    )
    assert response.status_code == 204
    assert len(client.app.state.store.checkouts) == before


def test_mcp_malformed_json_returns_parse_error(client) -> None:
    response = client.post("/ucp/mcp", data="{", headers={"Content-Type": "application/json"})
    assert response.status_code == 200
    payload = response.json()
    assert payload["error"]["code"] == -32700


def test_mcp_invalid_params_shape_returns_32602(client) -> None:
    response = client.post("/ucp/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": []})
    assert response.status_code == 200
    assert response.json()["error"]["code"] == -32602

    response = client.post(
        "/ucp/mcp",
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "create_checkout", "arguments": []},
        },
    )
    assert response.status_code == 200
    assert response.json()["error"]["code"] == -32602


def test_mcp_invalid_meta_and_idempotency_conflict_are_tool_errors(client) -> None:
    invalid_meta = _rpc(
        client,
        "tools/call",
        {"name": "create_checkout", "arguments": {"meta": {}, "checkout": {"line_items": []}}},
    )
    assert invalid_meta["result"]["isError"] is True
    assert invalid_meta["result"]["structuredContent"]["messages"][0]["code"] == "error.invalid_meta"

    same_idem = "11111111-1111-4111-8111-111111111111"
    first = _rpc(
        client,
        "tools/call",
        {
            "name": "create_checkout",
            "arguments": {
                "meta": {"ucp-agent": {"profile": "https://platform.example/.well-known/ucp"}, "idempotency-key": same_idem},
                "checkout": {"line_items": [{"id": "li1", "item": {"id": "flyer"}, "quantity": 1}]},
            },
        },
    )
    assert first["result"]["isError"] is False

    conflict = _rpc(
        client,
        "tools/call",
        {
            "name": "create_checkout",
            "arguments": {
                "meta": {"ucp-agent": {"profile": "https://platform.example/.well-known/ucp"}, "idempotency-key": same_idem},
                "checkout": {"line_items": [{"id": "li2", "item": {"id": "business_cards"}, "quantity": 1}]},
            },
        },
    )
    assert conflict["result"]["isError"] is True
    assert conflict["result"]["structuredContent"]["messages"][0]["code"] == "error.idempotency_conflict"


def test_mcp_initialize_downgrades_protocol_and_unknown_method(client) -> None:
    init = _rpc(
        client,
        'initialize',
        {'protocolVersion': '2099-01-01', 'capabilities': {'tools': {}}, 'clientInfo': {'name': 'pytest', 'version': '1.0'}},
    )
    assert init['result']['protocolVersion'] == '2025-06-18'

    unknown = _rpc(client, 'unknown/method')
    assert unknown['error']['code'] == -32601


def test_mcp_invalid_request_object_shape(client) -> None:
    response = client.post('/ucp/mcp', json=['not-an-object'])
    assert response.status_code == 200
    assert response.json()['error']['code'] == -32600


def test_mcp_wrong_typed_tool_arguments_return_error_result(client) -> None:
    cases = [
        ("get_checkout", {"meta": mcp_meta(include_idempotency=False), "id": 123}),
        ("get_order", {"meta": mcp_meta(include_idempotency=False), "id": 123}),
        ("request_order_cancellation", {"meta": mcp_meta(), "order_id": 123}),
        ("create_checkout", {"meta": mcp_meta(), "checkout": [1]}),
        ("update_checkout", {"meta": mcp_meta(), "id": "chk_1", "checkout": "x"}),
        ("complete_checkout", {"meta": mcp_meta(), "id": "chk_1", "checkout": "x"}),
        ("create_quote_request", {"meta": mcp_meta(), "quote_request": "x"}),
    ]

    for tool_name, arguments in cases:
        response = _rpc(client, "tools/call", {"name": tool_name, "arguments": arguments})
        assert response["result"]["isError"] is True
        assert response["result"]["structuredContent"]["messages"][0]["code"] == "error.invalid_params"


def test_mcp_notification_branches(client) -> None:
    response = client.post("/ucp/mcp", json={"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
    assert response.status_code == 204

    response = client.post("/ucp/mcp", json={"jsonrpc": "2.0", "method": "ping", "params": {}})
    assert response.status_code == 204

    response = client.post("/ucp/mcp", json={"jsonrpc": "2.0", "method": "unknown/notification", "params": {}})
    assert response.status_code == 204


def test_mcp_invalid_utf8_returns_parse_error(client) -> None:
    response = client.post("/ucp/mcp", data=bytes([0x80]), headers={"Content-Type": "application/json"})
    assert response.status_code == 200
    assert response.json()["error"]["code"] == -32700
