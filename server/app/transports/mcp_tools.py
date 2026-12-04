from __future__ import annotations

import json
from typing import Any

from app.envelope import business_error
from app.errors import IdempotencyConflict, ProtocolError
from app.headers import require_mcp_meta
from app.services import checkout as checkout_service
from app.services import orders as order_service
from app.services import rfq as rfq_service
from app.store import InMemoryStore

TOOL_SCHEMAS: dict[str, dict[str, Any]] = {
    "create_checkout": {
        "type": "object",
        "required": ["meta", "checkout"],
        "properties": {"meta": {"type": "object"}, "checkout": {"type": "object"}},
    },
    "get_checkout": {
        "type": "object",
        "required": ["meta", "id"],
        "properties": {"meta": {"type": "object"}, "id": {"type": "string"}},
    },
    "update_checkout": {
        "type": "object",
        "required": ["meta", "id", "checkout"],
        "properties": {"meta": {"type": "object"}, "id": {"type": "string"}, "checkout": {"type": "object"}},
    },
    "complete_checkout": {
        "type": "object",
        "required": ["meta", "id", "checkout"],
        "properties": {"meta": {"type": "object"}, "id": {"type": "string"}, "checkout": {"type": "object"}},
    },
    "cancel_checkout": {
        "type": "object",
        "required": ["meta", "id"],
        "properties": {"meta": {"type": "object"}, "id": {"type": "string"}},
    },
    "get_order": {
        "type": "object",
        "required": ["meta", "id"],
        "properties": {"meta": {"type": "object"}, "id": {"type": "string"}},
    },
    "create_quote_request": {
        "type": "object",
        "required": ["meta", "quote_request"],
        "properties": {"meta": {"type": "object"}, "quote_request": {"type": "object"}},
    },
    "get_quote_request": {
        "type": "object",
        "required": ["meta", "id"],
        "properties": {"meta": {"type": "object"}, "id": {"type": "string"}},
    },
    "submit_line_content": {
        "type": "object",
        "required": ["meta", "order_id", "line_item_id", "content"],
        "properties": {
            "meta": {"type": "object"},
            "order_id": {"type": "string"},
            "line_item_id": {"type": "string"},
            "content": {"type": "object"},
        },
    },
    "approve_line_proof": {
        "type": "object",
        "required": ["meta", "order_id", "line_item_id", "approval_status", "proof_artifact_id", "content_version"],
        "properties": {
            "meta": {"type": "object"},
            "order_id": {"type": "string"},
            "line_item_id": {"type": "string"},
            "approval_status": {"type": "string"},
            "proof_artifact_id": {"type": "string"},
            "content_version": {"type": "string"},
            "reason": {"type": "string"},
        },
    },
    "request_order_cancellation": {
        "type": "object",
        "required": ["meta", "order_id"],
        "properties": {"meta": {"type": "object"}, "order_id": {"type": "string"}, "reason": {"type": "string"}},
    },
}

MUTATING_TOOLS = {
    "create_checkout",
    "update_checkout",
    "complete_checkout",
    "cancel_checkout",
    "create_quote_request",
    "submit_line_content",
    "approve_line_proof",
    "request_order_cancellation",
}


def tools_catalog() -> list[dict[str, Any]]:
    descriptions = {
        "create_checkout": "Create checkout session",
        "get_checkout": "Get checkout session",
        "update_checkout": "Update checkout session",
        "complete_checkout": "Complete checkout session",
        "cancel_checkout": "Cancel checkout session",
        "get_order": "Get order",
        "create_quote_request": "Create RFQ",
        "get_quote_request": "Get RFQ",
        "submit_line_content": "Submit print content",
        "approve_line_proof": "Approve or reject proof",
        "request_order_cancellation": "Request order cancellation",
    }
    return [
        {"name": name, "description": descriptions[name], "inputSchema": TOOL_SCHEMAS[name]}
        for name in TOOL_SCHEMAS
    ]


def _mcp_result(payload: dict[str, Any], is_error: bool) -> dict[str, Any]:
    return {
        "content": [{"type": "text", "text": json.dumps(payload)}],
        "structuredContent": payload,
        "isError": is_error,
    }




def _validate_tool_arguments(name: str, arguments: dict[str, Any]) -> str | None:
    schema = TOOL_SCHEMAS[name]
    if not isinstance(arguments, dict):
        return "arguments must be a JSON object"

    required = schema.get("required", [])
    for key in required:
        if key not in arguments:
            return f"Missing required argument: {key}"

    properties = schema.get("properties", {})
    for key, definition in properties.items():
        if key not in arguments:
            continue
        expected_type = definition.get("type")
        value = arguments[key]
        if expected_type == "object" and not isinstance(value, dict):
            return f"Argument '{key}' must be an object"
        if expected_type == "string" and not isinstance(value, str):
            return f"Argument '{key}' must be a string"

    return None

def call_tool(store: InMemoryStore, name: str, arguments: dict[str, Any], endpoint_base_url: str) -> dict[str, Any]:
    if not isinstance(name, str) or name not in TOOL_SCHEMAS:
        return _mcp_result(business_error("error.tool_not_found", f"Unknown MCP tool: {name}"), True)

    validation_error = _validate_tool_arguments(name, arguments)
    if validation_error:
        return _mcp_result(business_error("error.invalid_params", validation_error), True)

    require_idempotency = name in MUTATING_TOOLS
    try:
        meta = arguments.get("meta")
        idempotency_key = require_mcp_meta(meta, require_idempotency=require_idempotency)
    except ProtocolError as exc:
        return _mcp_result(business_error("error.invalid_meta", exc.message), True)

    payload_for_idem = arguments
    if require_idempotency:
        try:
            cached = store.check_idempotency(idempotency_key, f"mcp:{name}", payload_for_idem)
        except IdempotencyConflict as exc:
            return _mcp_result(business_error("error.idempotency_conflict", exc.message), True)
        if cached is not None:
            return _mcp_result(cached, cached.get("ucp", {}).get("status") == "error")

    if name == "create_checkout":
        payload = checkout_service.create_checkout(store, arguments.get("checkout", {}))
    elif name == "get_checkout":
        payload = checkout_service.get_checkout(store, arguments.get("id"))
        if payload is None:
            payload = business_error("error.checkout_not_found", "Checkout not found")
    elif name == "update_checkout":
        payload = checkout_service.update_checkout(store, arguments.get("id"), arguments.get("checkout", {}))
    elif name == "complete_checkout":
        payload = checkout_service.complete_checkout(store, arguments.get("id"), arguments.get("checkout", {}), endpoint_base_url)
    elif name == "cancel_checkout":
        payload = checkout_service.cancel_checkout(store, arguments.get("id"))
    elif name == "get_order":
        payload = order_service.get_order(store, arguments.get("id"))
        if payload is None:
            payload = business_error("error.order_not_found", "Order not found")
    elif name == "create_quote_request":
        payload = rfq_service.create_quote_request(store, arguments.get("quote_request", {}))
    elif name == "get_quote_request":
        payload = rfq_service.get_quote_request(store, arguments.get("id"))
        if payload is None:
            payload = business_error("error.rfq_not_found", "RFQ not found")
    elif name == "submit_line_content":
        payload = order_service.submit_line_content(
            store,
            arguments.get("order_id"),
            arguments.get("line_item_id"),
            arguments.get("content", {}),
        )
    elif name == "approve_line_proof":
        payload = order_service.approve_line_proof(
            store,
            arguments.get("order_id"),
            arguments.get("line_item_id"),
            arguments.get("approval_status"),
            arguments.get("proof_artifact_id"),
            arguments.get("content_version"),
            arguments.get("reason"),
        )
    else:
        payload = order_service.request_order_cancellation(store, arguments.get("order_id"), arguments.get("reason"))

    if require_idempotency and idempotency_key and payload.get("ucp", {}).get("status") != "error":
        store.save_idempotency(idempotency_key, f"mcp:{name}", payload_for_idem, payload)

    return _mcp_result(payload, payload.get("ucp", {}).get("status") == "error")