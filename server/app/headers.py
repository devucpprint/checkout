from __future__ import annotations

from uuid import UUID

from app.errors import ProtocolError


def _must_uuid(name: str, value: str | None) -> str:
    if value is None:
        raise ProtocolError(400, f"Missing required header: {name}")
    try:
        UUID(value)
    except ValueError as exc:
        raise ProtocolError(400, f"Invalid UUID header: {name}") from exc
    return value


def require_print_headers(
    request_id: str | None,
    ucp_agent: str | None,
    idempotency_key: str | None = None,
    require_idempotency: bool = False,
) -> None:
    _must_uuid("Request-Id", request_id)
    if not ucp_agent:
        raise ProtocolError(400, "Missing required header: UCP-Agent")
    if require_idempotency:
        _must_uuid("Idempotency-Key", idempotency_key)