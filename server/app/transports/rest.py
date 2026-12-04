from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Header, Request
from fastapi.responses import JSONResponse

from app.envelope import business_error
from app.errors import ProtocolError
from app.headers import require_rest_headers
from app.services import checkout as checkout_service
from app.services import orders as order_service
from app.services import rfq as rfq_service


def _must_object(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ProtocolError(400, f"{label} body must be a JSON object")
    return value


def create_rest_router() -> APIRouter:
    router = APIRouter()

    @router.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @router.get("/.well-known/ucp")
    async def discovery(request: Request) -> dict[str, Any]:
        base_url = request.app.state.base_url_from_request(request)
        endpoint_base = f"{base_url}/ucp"
        return {
            "ucp": {
                "version": "2026-08-25",
                "services": {
                    "dev.ucp.shopping": [
                        {
                            "version": "2026-08-25",
                            "transport": "rest",
                            "endpoint": endpoint_base,
                            "schema": "https://ucp.dev/2026-08-25/services/shopping/rest.openapi.json",
                            "spec": "https://ucp.dev/2026-08-25/specification/shopping/rest/",
                        },
                        {
                            "version": "2026-08-25",
                            "transport": "mcp",
                            "endpoint": f"{endpoint_base}/mcp",
                            "schema": "https://ucp.dev/2026-08-25/services/shopping/mcp.openrpc.json",
                            "spec": "https://ucp.dev/2026-08-25/specification/shopping/mcp/",
                        },
                    ],
                    "dev.ucp.print.workflow": [
                        {
                            "version": "2026-08-25",
                            "transport": "rest",
                            "endpoint": endpoint_base,
                            "schema": "https://raw.githubusercontent.com/devucpprint/checkout/preliminary/prototype/1/source/services/print/rest.openapi.json",
                            "spec": "https://github.com/devucpprint/checkout/blob/preliminary/prototype/1/docs/specification/print/index.md",
                        },
                        {
                            "version": "2026-08-25",
                            "transport": "mcp",
                            "endpoint": f"{endpoint_base}/mcp",
                            "schema": "https://raw.githubusercontent.com/devucpprint/checkout/preliminary/prototype/1/source/services/print/mcp.openrpc.json",
                            "spec": "https://github.com/devucpprint/checkout/blob/preliminary/prototype/1/docs/specification/print/index.md",
                        },
                    ],
                },
                "capabilities": {
                    "dev.ucp.shopping.checkout": [
                        {
                            "version": "2026-08-25",
                            "schema": "https://ucp.dev/2026-08-25/schemas/shopping/checkout.json",
                            "spec": "https://ucp.dev/2026-08-25/specification/shopping/checkout/",
                        }
                    ],
                    "dev.ucp.shopping.order": [
                        {
                            "version": "2026-08-25",
                            "schema": "https://ucp.dev/2026-08-25/schemas/shopping/order.json",
                            "spec": "https://ucp.dev/2026-08-25/specification/shopping/order/",
                        }
                    ],
                    "dev.ucp.print": [
                        {
                            "version": "2026-08-25",
                            "extends": ["dev.ucp.shopping.checkout", "dev.ucp.shopping.order"],
                            "spec": "https://github.com/devucpprint/checkout/blob/preliminary/prototype/1/docs/specification/print/index.md",
                            "schema": "https://raw.githubusercontent.com/devucpprint/checkout/preliminary/prototype/1/source/schemas/print/print.json",
                        }
                    ],
                },
                "payment_handlers": request.app.state.store.payment_handlers(),
            }
        }

    @router.post("/ucp/checkout-sessions")
    async def create_checkout(
        request: Request,
        body: Any = Body(...),
        request_id: str | None = Header(default=None, alias="Request-Id"),
        ucp_agent: str | None = Header(default=None, alias="UCP-Agent"),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> JSONResponse:
        require_rest_headers(request_id, ucp_agent, idempotency_key, require_idempotency=True)
        payload = _must_object(body, "checkout")
        cached = request.app.state.store.check_idempotency(idempotency_key, "create_checkout", payload)
        if cached is not None:
            return JSONResponse(status_code=201, content=cached)

        result = checkout_service.create_checkout(request.app.state.store, payload)
        if result.get("ucp", {}).get("status") != "error":
            request.app.state.store.save_idempotency(idempotency_key, "create_checkout", payload, result)
            return JSONResponse(status_code=201, content=result)
        return JSONResponse(status_code=200, content=result)

    @router.get("/ucp/checkout-sessions/{checkout_id}")
    async def get_checkout(
        request: Request,
        checkout_id: str,
        request_id: str | None = Header(default=None, alias="Request-Id"),
        ucp_agent: str | None = Header(default=None, alias="UCP-Agent"),
    ) -> JSONResponse:
        require_rest_headers(request_id, ucp_agent)
        checkout = checkout_service.get_checkout(request.app.state.store, checkout_id)
        if checkout is None:
            return JSONResponse(status_code=200, content=business_error("error.checkout_not_found", "Checkout not found"))
        return JSONResponse(content=checkout)

    @router.put("/ucp/checkout-sessions/{checkout_id}")
    async def update_checkout(
        request: Request,
        checkout_id: str,
        body: Any = Body(...),
        request_id: str | None = Header(default=None, alias="Request-Id"),
        ucp_agent: str | None = Header(default=None, alias="UCP-Agent"),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> JSONResponse:
        require_rest_headers(request_id, ucp_agent, idempotency_key, require_idempotency=True)
        payload = _must_object(body, "checkout")
        idem_payload = {"checkout_id": checkout_id, "checkout": payload}
        cached = request.app.state.store.check_idempotency(idempotency_key, "update_checkout", idem_payload)
        if cached is not None:
            return JSONResponse(content=cached)

        result = checkout_service.update_checkout(request.app.state.store, checkout_id, payload)
        if result.get("ucp", {}).get("status") != "error":
            request.app.state.store.save_idempotency(idempotency_key, "update_checkout", idem_payload, result)
        return JSONResponse(content=result)

    @router.post("/ucp/checkout-sessions/{checkout_id}/complete")
    async def complete_checkout(
        request: Request,
        checkout_id: str,
        body: Any = Body(...),
        request_id: str | None = Header(default=None, alias="Request-Id"),
        ucp_agent: str | None = Header(default=None, alias="UCP-Agent"),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> JSONResponse:
        require_rest_headers(request_id, ucp_agent, idempotency_key, require_idempotency=True)
        payload = _must_object(body, "checkout")
        idem_payload = {"checkout_id": checkout_id, "checkout": payload}
        cached = request.app.state.store.check_idempotency(idempotency_key, "complete_checkout", idem_payload)
        if cached is not None:
            return JSONResponse(content=cached)

        endpoint_base_url = f"{request.app.state.base_url_from_request(request)}/ucp"
        result = checkout_service.complete_checkout(request.app.state.store, checkout_id, payload, endpoint_base_url)
        if result.get("ucp", {}).get("status") != "error":
            request.app.state.store.save_idempotency(idempotency_key, "complete_checkout", idem_payload, result)
        return JSONResponse(content=result)

    @router.post("/ucp/checkout-sessions/{checkout_id}/cancel")
    async def cancel_checkout(
        request: Request,
        checkout_id: str,
        request_id: str | None = Header(default=None, alias="Request-Id"),
        ucp_agent: str | None = Header(default=None, alias="UCP-Agent"),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> JSONResponse:
        require_rest_headers(request_id, ucp_agent, idempotency_key, require_idempotency=True)
        idem_payload = {"checkout_id": checkout_id}
        cached = request.app.state.store.check_idempotency(idempotency_key, "cancel_checkout", idem_payload)
        if cached is not None:
            return JSONResponse(content=cached)

        result = checkout_service.cancel_checkout(request.app.state.store, checkout_id)
        if result.get("ucp", {}).get("status") != "error":
            request.app.state.store.save_idempotency(idempotency_key, "cancel_checkout", idem_payload, result)
        return JSONResponse(content=result)

    @router.get("/ucp/orders/{order_id}")
    async def get_order(
        request: Request,
        order_id: str,
        request_id: str | None = Header(default=None, alias="Request-Id"),
        ucp_agent: str | None = Header(default=None, alias="UCP-Agent"),
    ) -> JSONResponse:
        require_rest_headers(request_id, ucp_agent)
        order = order_service.get_order(request.app.state.store, order_id)
        if order is None:
            return JSONResponse(status_code=200, content=business_error("error.order_not_found", "Order not found"))
        return JSONResponse(content=order)

    @router.post("/ucp/print/quote-requests")
    async def create_quote_request(
        request: Request,
        body: Any = Body(...),
        request_id: str | None = Header(default=None, alias="Request-Id"),
        ucp_agent: str | None = Header(default=None, alias="UCP-Agent"),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> JSONResponse:
        require_rest_headers(request_id, ucp_agent, idempotency_key, require_idempotency=True)
        payload = _must_object(body, "quote_request")
        cached = request.app.state.store.check_idempotency(idempotency_key, "create_quote_request", payload)
        if cached is not None:
            return JSONResponse(status_code=201, content=cached)

        result = rfq_service.create_quote_request(request.app.state.store, payload)
        if result.get("ucp", {}).get("status") != "error":
            request.app.state.store.save_idempotency(idempotency_key, "create_quote_request", payload, result)
            return JSONResponse(status_code=201, content=result)
        return JSONResponse(status_code=200, content=result)

    @router.get("/ucp/print/quote-requests/{rfq_id}")
    async def get_quote_request(
        request: Request,
        rfq_id: str,
        request_id: str | None = Header(default=None, alias="Request-Id"),
        ucp_agent: str | None = Header(default=None, alias="UCP-Agent"),
    ) -> JSONResponse:
        require_rest_headers(request_id, ucp_agent)
        rfq = rfq_service.get_quote_request(request.app.state.store, rfq_id)
        if rfq is None:
            return JSONResponse(status_code=200, content=business_error("error.rfq_not_found", "RFQ not found"))
        return JSONResponse(content=rfq)

    @router.post("/ucp/orders/{order_id}/print/line-items/{line_item_id}/content")
    async def submit_line_content(
        request: Request,
        order_id: str,
        line_item_id: str,
        body: Any = Body(...),
        request_id: str | None = Header(default=None, alias="Request-Id"),
        ucp_agent: str | None = Header(default=None, alias="UCP-Agent"),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> JSONResponse:
        require_rest_headers(request_id, ucp_agent, idempotency_key, require_idempotency=True)
        payload = _must_object(body, "content")
        idem_payload = {"order_id": order_id, "line_item_id": line_item_id, "content": payload}
        cached = request.app.state.store.check_idempotency(idempotency_key, "submit_line_content", idem_payload)
        if cached is not None:
            return JSONResponse(content=cached)

        result = order_service.submit_line_content(request.app.state.store, order_id, line_item_id, payload)
        if result.get("ucp", {}).get("status") != "error":
            request.app.state.store.save_idempotency(idempotency_key, "submit_line_content", idem_payload, result)
        return JSONResponse(content=result)

    @router.post("/ucp/orders/{order_id}/print/line-items/{line_item_id}/proof-approvals")
    async def approve_line_proof(
        request: Request,
        order_id: str,
        line_item_id: str,
        body: Any = Body(...),
        request_id: str | None = Header(default=None, alias="Request-Id"),
        ucp_agent: str | None = Header(default=None, alias="UCP-Agent"),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> JSONResponse:
        require_rest_headers(request_id, ucp_agent, idempotency_key, require_idempotency=True)
        payload = _must_object(body, "proof")
        idem_payload = {"order_id": order_id, "line_item_id": line_item_id, "proof": payload}
        cached = request.app.state.store.check_idempotency(idempotency_key, "approve_line_proof", idem_payload)
        if cached is not None:
            return JSONResponse(content=cached)

        if not payload.get("approval_status") or not payload.get("proof_artifact_id") or not payload.get("content_version"):
            return JSONResponse(
                content=business_error(
                    "error.missing_field",
                    "approval_status, proof_artifact_id, and content_version are required",
                )
            )

        result = order_service.approve_line_proof(
            request.app.state.store,
            order_id,
            line_item_id,
            payload.get("approval_status"),
            payload.get("proof_artifact_id"),
            payload.get("content_version"),
            payload.get("reason"),
        )
        if result.get("ucp", {}).get("status") != "error":
            request.app.state.store.save_idempotency(idempotency_key, "approve_line_proof", idem_payload, result)
        return JSONResponse(content=result)

    @router.post("/ucp/orders/{order_id}/print/cancellation")
    async def request_order_cancellation(
        request: Request,
        order_id: str,
        body: Any = Body(default=None),
        request_id: str | None = Header(default=None, alias="Request-Id"),
        ucp_agent: str | None = Header(default=None, alias="UCP-Agent"),
        idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    ) -> JSONResponse:
        require_rest_headers(request_id, ucp_agent, idempotency_key, require_idempotency=True)
        payload = {} if body is None else _must_object(body, "cancellation")
        idem_payload = {"order_id": order_id, "cancellation": payload}
        cached = request.app.state.store.check_idempotency(idempotency_key, "request_order_cancellation", idem_payload)
        if cached is not None:
            return JSONResponse(content=cached)

        result = order_service.request_order_cancellation(request.app.state.store, order_id, payload.get("reason"))
        if result.get("ucp", {}).get("status") != "error":
            request.app.state.store.save_idempotency(idempotency_key, "request_order_cancellation", idem_payload, result)
        return JSONResponse(content=result)

    return router