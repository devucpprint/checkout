from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    host: str = "0.0.0.0"
    port: int = 8080
    public_base_url: str | None = None
    catalog_csv: Path = Path("server/data/products.csv")
    auto_approve_proofs: bool = False
    state_ttl_seconds: int = 3600
    state_max_records: int = 2000

    @classmethod
    def from_env(cls) -> "Settings":
        port = int(os.getenv("PORT", "8080"))
        catalog_csv = Path(os.getenv("CATALOG_CSV", "server/data/products.csv"))
        return cls(
            port=port,
            public_base_url=os.getenv("PUBLIC_BASE_URL") or None,
            catalog_csv=catalog_csv,
            auto_approve_proofs=os.getenv("AUTO_APPROVE_PROOFS", "false").lower() == "true",
            state_ttl_seconds=int(os.getenv("STATE_TTL_SECONDS", "3600")),
            state_max_records=int(os.getenv("STATE_MAX_RECORDS", "2000")),
        )