from __future__ import annotations

from uuid import uuid4

import pytest

from app.errors import ProtocolError
from app.headers import require_mcp_meta, require_rest_headers


def test_require_rest_headers_missing_ucp_agent() -> None:
    with pytest.raises(ProtocolError, match="Missing required header: UCP-Agent"):
        require_rest_headers(str(uuid4()), None)


def test_require_mcp_meta_optional_idempotency_invalid_uuid() -> None:
    with pytest.raises(ProtocolError, match="Invalid UUID header: meta.idempotency-key"):
        require_mcp_meta(
            {"ucp-agent": {"profile": "https://platform.example/.well-known/ucp"}, "idempotency-key": "bad"},
            require_idempotency=False,
        )


def test_require_mcp_meta_requires_string_idempotency_key() -> None:
    with pytest.raises(ProtocolError, match="meta.idempotency-key is required"):
        require_mcp_meta({"ucp-agent": {"profile": "https://platform.example/.well-known/ucp"}}, require_idempotency=True)
