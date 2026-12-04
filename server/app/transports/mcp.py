from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from app.errors import ProtocolError
from app.transports.mcp_tools import call_tool, tools_catalog

SUPPORTED_PROTOCOL_VERSION = "2025-06-18"


def create_mcp_router() -> APIRouter:
    router = APIRouter()

    @router.post("/ucp/mcp")
    async def mcp_endpoint(request: Request) -> Response:
        body = await request.json()
        if not isinstance(body, dict):
            raise ProtocolError(400, "MCP request must be a JSON object")

        request_id = body.get("id")
        method = body.get("method")
        params = body.get("params") or {}

        if request_id is None:
            if method == "notifications/initialized":
                return Response(status_code=204)
            if method == "tools/call":
                name = (params or {}).get("name")
                arguments = (params or {}).get("arguments") or {}
                endpoint_base_url = f"{request.app.state.base_url_from_request(request)}/ucp"
                call_tool(request.app.state.store, name, arguments, endpoint_base_url)
            return Response(status_code=204)

        if method == "initialize":
            client_version = params.get("protocolVersion") if isinstance(params, dict) else None
            protocol_version = client_version or SUPPORTED_PROTOCOL_VERSION
            if protocol_version != SUPPORTED_PROTOCOL_VERSION:
                protocol_version = SUPPORTED_PROTOCOL_VERSION
            result: Any = {
                "protocolVersion": protocol_version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "ucp-print-demo", "version": "0.2.0"},
            }
            return JSONResponse(content={"jsonrpc": "2.0", "id": request_id, "result": result})

        if method == "tools/list":
            return JSONResponse(content={"jsonrpc": "2.0", "id": request_id, "result": {"tools": tools_catalog()}})

        if method == "tools/call":
            name = params.get("name")
            arguments = params.get("arguments") or {}
            endpoint_base_url = f"{request.app.state.base_url_from_request(request)}/ucp"
            result = call_tool(request.app.state.store, name, arguments, endpoint_base_url)
            return JSONResponse(content={"jsonrpc": "2.0", "id": request_id, "result": result})

        return JSONResponse(
            content={
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            }
        )

    return router