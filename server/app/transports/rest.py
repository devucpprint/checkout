from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Header, Request
from fastapi.responses import JSONResponse

from app.envelope import business_error
from app.headers import require_print_headers
from app.services import checkout as checkout_service
from app.services import orders as order_service
from app.services import rfq as rfq_service


def create_rest_router() -> APIRouter:
    router = APIRouter()

    @router.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @router.get("/.well-known/ucp")
    async def discovery(request: Request) -> dict[str, Any]:
        base_url = request.app.state.base_url_from_request(request)
        return {
            "ucp": {
                "version": "2026-08-25",
                "services": {
                    "dev.ucp.shopping.checkout": [
                        {
                            "version": "2026-08-25",
                            "transport": "rest",
                            "endpoint": f"{base_url}/ucp",
                            "schema": "https://ucp.dev/2026-08-25/schemas/shopping/checkout.json",
                            "spec": "https://ucp.dev/specification/2026-08-25/checkout",
                        }
                    ],
                    "dev.ucp.shopping.order": [
                        {
                            "version": "2026-08-25",
                            "transport": "rest",
                            "endpoint": f"{base_url}/ucp",
                            "schema": "https://ucp.dev/2026-08-25/schemas/shopping/order.json",
                            "spec": "https://ucp.dev/specification/2026-08-25/order",
                        }
                    ],
                    "dev.ucp.print.workflow": [
                        {
                            "version": "2026-08-25",
                            "transport": "rest",
                            "endpoint": f"{base_url}/ucp",
                            "schema": "https://raw.githubusercontent.com/devucpprint/checkout/preliminary/prototype/1/source/services/print/rest.openapi.json",
                            "spec": "https://github.com/devucpprint/checkout/blob/preliminary/prototype/1/docs/specification/print/index.md",
                        },
                        {
                            "version": "2026-08-25",
                            "transport": "mcp",
                            "endpoint": f"{base_url}/ucp/mcp",
                            "schema": "https://raw.githubusercontent.com/devucpprint/checkout/preliminary/prototype/1/source/services/print/mcp.openrpc.json",
                            "spec": "https://github.com/devucpprint/checkout/blob/preliminary/prototype/1/docs/specification/print/index.md",
                        },
                    ],
                },
                "capabilities": {
                    "dev.ucp.print": [
                        {
                            "version": "2026-08-25",
                            "extends": ["dev.ucp.shopping.checkout", "dev.ucp.shopping.order"],
                            "spec": "https://github.com/devucpprint/checkout/blob/preliminary/prototype/1/docs/specification/print/index.md",
                            "schema": "https://raw.githubusercontent.com/devucpprint/checkout/preliminary/prototype/1/source/schemas/print/print.json",
                        }
                    ]
                },
                "payment_handlers": request.app.state.store.payment_handlers(),
            }
        }

    @router.post("/ucp/checkouts")
    async def create_checkout(request: Request, body: dict[str, Any]) -> JSONResponse:
        result = checkout_service.create_checkout(request.app.state.store, body)
        status = 200 if result.get("ucp", {}).get("status") == "error" else 201
        return JSONResponse(status_code=status, content=result)

    @router.get("/ucp/checkouts/{checkout_id}")
    async def get_checkout(request: Request, checkout_id: str) -> JSONResponse:
        checkout = checkout_service.get_checkout(request.app.state.store, checkout_id)
        if checkout is None:
            return JSONResponse(status_code=200, content=business_error("error.checkout_not_found", "Checkout not found"))
        return JSONResponse(content=checkout)

    @router.post("/ucp/checkouts/{checkout_id}")
    async def update_checkout(request: Request, checkout_id: str, body: dict[str, Any]) -> JSONResponse:
        return JSONResponse(content=checkout_service.update_checkout(request.app.state.store, checkout_id, body))

    @router.post("/ucp/checkouts/{checkout_id}/complete")
    async def complete_checkout(request: Request, checkout_id: str, body: dict[str, Any]) -> JSONResponse:
        base_url = request.app.state.base_url_from_request(request)
        return JSONResponse(content=checkout_service.complete_checkout(request.app.state.store, checkout_id, body, base_url))

    @router.get("/ucp/orders/{order_id}")
    async def get_order(request: Request, order_id: str) -> JSONResponse:
        order = order_service.get_order(request.app.state.store, order_id)
        if order is None:
            return JSONResponse(status_code=200, content=business_error("error.order_not_found", "Order not found"))
        return JSONResponse(content=order)

    @router.post("/ucp/print/quote-requests")
    async def create_quote_request(
        request: Request,
        body: dict[str, Any],
        request_id: str | None = Header(default=None, alias="Request-Id"),
        ucp_agent: str | None = Header(default=None, alias="UCP-Agent"),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> JSONResponse:
        require_print_headers(request_id, ucp_agent, idempotency_key, require_idempotency=True)
        cached = request.app.state.store.check_idempotency(idempotency_key, "create_quote_request", body)
        if cached is not None:
            return JSONResponse(status_code=201, content=cached)

        result = rfq_service.create_quote_request(request.app.state.store, body)
        if result.get("ucp", {}).get("status") != "error":
            request.app.state.store.save_idempotency(idempotency_key, "create_quote_request", body, result)
            return JSONResponse(status_code=201, content=result)
        return JSONResponse(content=result)

    @router.get("/ucp/print/quote-requests/{rfq_id}")
    async def get_quote_request(
        request: Request,
        rfq_id: str,
        request_id: str | None = Header(default=None, alias="Request-Id"),
        ucp_agent: str | None = Header(default=None, alias="UCP-Agent"),
    ) -> JSONResponse:
        require_print_headers(request_id, ucp_agent)
        rfq = rfq_service.get_quote_request(request.app.state.store, rfq_id)
        if rfq is None:
            return JSONResponse(status_code=200, content=business_error("error.rfq_not_found", "RFQ not found"))
        return JSONResponse(content=rfq)

    @router.post("/ucp/orders/{order_id}/print/line-items/{line_item_id}/content")
    async def submit_line_content(
        request: Request,
        order_id: str,
        line_item_id: str,
        body: dict[str, Any],
        request_id: str | None = Header(default=None, alias="Request-Id"),
        ucp_agent: str | None = Header(default=None, alias="UCP-Agent"),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> JSONResponse:
        require_print_headers(request_id, ucp_agent, idempotency_key, require_idempotency=True)
        cached = request.app.state.store.check_idempotency(idempotency_key, "submit_line_content", body)
        if cached is not None:
            return JSONResponse(content=cached)

        result = order_service.submit_line_content(request.app.state.store, order_id, line_item_id, body)
        if result.get("ucp", {}).get("status") != "error":
            request.app.state.store.save_idempotency(idempotency_key, "submit_line_content", body, result)
        return JSONResponse(content=result)

    @router.post("/ucp/orders/{order_id}/print/line-items/{line_item_id}/proof-approvals")
    async def approve_line_proof(
        request: Request,
        order_id: str,
        line_item_id: str,
        body: dict[str, Any],
        request_id: str | None = Header(default=None, alias="Request-Id"),
        ucp_agent: str | None = Header(default=None, alias="UCP-Agent"),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> JSONResponse:
        require_print_headers(request_id, ucp_agent, idempotency_key, require_idempotency=True)
        cached = request.app.state.store.check_idempotency(idempotency_key, "approve_line_proof", body)
        if cached is not None:
            return JSONResponse(content=cached)

        result = order_service.approve_line_proof(
            request.app.state.store,
            order_id,
            line_item_id,
            body["approval_status"],
            body["proof_artifact_id"],
            body["content_version"],
            body.get("reason"),
        )
        if result.get("ucp", {}).get("status") != "error":
            request.app.state.store.save_idempotency(idempotency_key, "approve_line_proof", body, result)
        return JSONResponse(content=result)

    @router.post("/ucp/orders/{order_id}/print/cancellation")
    async def request_order_cancellation(
        request: Request,
        order_id: str,
        body: dict[str, Any] | None = None,
        request_id: str | None = Header(default=None, alias="Request-Id"),
        ucp_agent: str | None = Header(default=None, alias="UCP-Agent"),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> JSONResponse:
        require_print_headers(request_id, ucp_agent, idempotency_key, require_idempotency=True)
        payload = body or {}
        cached = request.app.state.store.check_idempotency(idempotency_key, "request_order_cancellation", payload)
        if cached is not None:
            return JSONResponse(content=cached)

        result = order_service.request_order_cancellation(request.app.state.store, order_id, payload.get("reason"))
        if result.get("ucp", {}).get("status") != "error":
            request.app.state.store.save_idempotency(idempotency_key, "request_order_cancellation", payload, result)
        return JSONResponse(content=result)

    return router