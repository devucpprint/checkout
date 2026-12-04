from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.transports.mcp_tools import call_tool, tools_catalog


def create_mcp_router() -> APIRouter:
    router = APIRouter()

    @router.post("/ucp/mcp")
    async def mcp_endpoint(request: Request) -> JSONResponse:
        body = await request.json()
        method = body.get("method")
        request_id = body.get("id")
        params = body.get("params") or {}

        try:
            if method == "initialize":
                result: Any = {
                    "protocolVersion": "2026-01-01",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "ucp-print-demo", "version": "0.1.0"},
                }
            elif method == "tools/list":
                result = {"tools": tools_catalog()}
            elif method == "tools/call":
                tool_name = params.get("name")
                arguments = params.get("arguments") or {}
                base_url = request.app.state.base_url_from_request(request)
                result = call_tool(request.app.state.store, tool_name, arguments, base_url)
            else:
                return JSONResponse(
                    status_code=200,
                    content={"jsonrpc": "2.0", "id": request_id, "error": {"code": -32601, "message": f"Method not found: {method}"}},
                )
        except KeyError as exc:
            return JSONResponse(
                status_code=200,
                content={"jsonrpc": "2.0", "id": request_id, "error": {"code": -32602, "message": str(exc)}},
            )

        return JSONResponse(content={"jsonrpc": "2.0", "id": request_id, "result": result})

    return router