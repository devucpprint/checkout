from __future__ import annotations

from typing import Any

from app.services import checkout as checkout_service
from app.services import orders as order_service
from app.services import rfq as rfq_service
from app.store import InMemoryStore


def tools_catalog() -> list[dict[str, Any]]:
    return [
        {"name": "create_checkout", "description": "Create checkout"},
        {"name": "get_checkout", "description": "Get checkout"},
        {"name": "update_checkout", "description": "Update checkout"},
        {"name": "complete_checkout", "description": "Complete checkout"},
        {"name": "get_order", "description": "Get order"},
        {"name": "create_quote_request", "description": "Create RFQ"},
        {"name": "get_quote_request", "description": "Get RFQ"},
        {"name": "submit_line_content", "description": "Submit content"},
        {"name": "approve_line_proof", "description": "Approve proof"},
        {"name": "request_order_cancellation", "description": "Cancel order"},
    ]


def call_tool(store: InMemoryStore, name: str, arguments: dict[str, Any], base_url: str) -> Any:
    if name == "create_checkout":
        return checkout_service.create_checkout(store, arguments.get("checkout", arguments))
    if name == "get_checkout":
        return checkout_service.get_checkout(store, arguments["id"])
    if name == "update_checkout":
        return checkout_service.update_checkout(
            store,
            arguments["id"],
            arguments.get("checkout", arguments),
        )
    if name == "complete_checkout":
        return checkout_service.complete_checkout(
            store,
            arguments["id"],
            arguments.get("checkout", arguments),
            base_url,
        )
    if name == "get_order":
        return order_service.get_order(store, arguments["id"])
    if name == "create_quote_request":
        return rfq_service.create_quote_request(store, arguments.get("quote_request", arguments))
    if name == "get_quote_request":
        return rfq_service.get_quote_request(store, arguments["id"])
    if name == "submit_line_content":
        return order_service.submit_line_content(
            store,
            arguments["order_id"],
            arguments["line_item_id"],
            arguments.get("content", arguments),
        )
    if name == "approve_line_proof":
        return order_service.approve_line_proof(
            store,
            arguments["order_id"],
            arguments["line_item_id"],
            arguments["approval_status"],
            arguments["proof_artifact_id"],
            arguments["content_version"],
            arguments.get("reason"),
        )
    if name == "request_order_cancellation":
        return order_service.request_order_cancellation(store, arguments["order_id"], arguments.get("reason"))
    raise KeyError(f"Unknown MCP tool: {name}")