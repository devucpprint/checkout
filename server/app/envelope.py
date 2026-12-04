from __future__ import annotations

from typing import Any

UCP_VERSION = "2026-08-25"


def base_ucp(status: str, payment_handlers: dict[str, list[dict[str, Any]]] | None = None) -> dict[str, Any]:
    ucp: dict[str, Any] = {
        "version": UCP_VERSION,
        "status": status,
    }
    if payment_handlers is not None:
        ucp["payment_handlers"] = payment_handlers
    return ucp


def business_error(code: str, content: str, *, severity: str = "recoverable") -> dict[str, Any]:
    return {
        "ucp": base_ucp("error", payment_handlers={}),
        "messages": [
            {
                "type": "error",
                "code": code,
                "content": content,
                "severity": severity,
            }
        ],
    }