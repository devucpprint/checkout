from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Request, Response
from fastapi.responses import JSONResponse

from app.transports.mcp_tools import call_tool, tools_catalog

SUPPORTED_PROTOCOL_VERSION = "2025-06-18"


def _jsonrpc_error(request_id: Any, code: int, message: str) -> JSONResponse:
    return JSONResponse(content={"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}})


def create_mcp_router() -> APIRouter:
    router = APIRouter()

    @router.post("/ucp/mcp")
    async def mcp_endpoint(request: Request) -> Response:
        try:
            body = await request.json()
        except (json.JSONDecodeError, UnicodeDecodeError):
            return _jsonrpc_error(None, -32700, "Parse error")

        if not isinstance(body, dict):
            return _jsonrpc_error(None, -32600, "Invalid Request")

        request_id = body.get("id")
        method = body.get("method")

        params = body.get("params")
        if params is None:
            params = {}
        if not isinstance(params, dict):
            return _jsonrpc_error(request_id, -32602, "Invalid params")

        if request_id is None:
            if method == "notifications/initialized":
                return Response(status_code=204)
            if method == "tools/call":
                return Response(status_code=204)
            if method == "ping":
                return Response(status_code=204)
            return Response(status_code=204)

        if method == "initialize":
            client_version = params.get("protocolVersion")
            protocol_version = client_version or SUPPORTED_PROTOCOL_VERSION
            if protocol_version != SUPPORTED_PROTOCOL_VERSION:
                protocol_version = SUPPORTED_PROTOCOL_VERSION
            result: Any = {
                "protocolVersion": protocol_version,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": "ucp-print-demo", "version": "0.2.0"},
            }
            return JSONResponse(content={"jsonrpc": "2.0", "id": request_id, "result": result})

        if method == "ping":
            return JSONResponse(content={"jsonrpc": "2.0", "id": request_id, "result": {}})

        if method == "tools/list":
            return JSONResponse(content={"jsonrpc": "2.0", "id": request_id, "result": {"tools": tools_catalog()}})

        if method == "tools/call":
            name = params.get("name")
            arguments = params.get("arguments", {})
            if not isinstance(arguments, dict):
                return _jsonrpc_error(request_id, -32602, "Invalid params")
            endpoint_base_url = f"{request.app.state.base_url_from_request(request)}/ucp"
            result = call_tool(request.app.state.store, name, arguments, endpoint_base_url)
            return JSONResponse(content={"jsonrpc": "2.0", "id": request_id, "result": result})

        return _jsonrpc_error(request_id, -32601, f"Method not found: {method}")

    return router
