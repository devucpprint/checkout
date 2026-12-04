# checkout
Developing print-specific extensions to the Universal Commerce Protocol (UCP) to support the requirements of print procurement.

## Print checkout extension contents

- `source/schemas/print/`: print extension schemas, type schemas, and fixture tests.
- `source/services/print/`: draft REST (OpenAPI) and MCP (OpenRPC) workflow contracts.
- `docs/specification/print/index.md`: standalone print extension specification text and examples.
- `scripts/test_print_extension_qm.py`: focused validation tests for schemas/services.

Standard UCP shopping/common references are pinned to `https://ucp.dev/2026-08-25/schemas/...`.

## Print demo server

See [`server/README.md`](server/README.md) for running, Docker, Cloud Run deployment, and CI details (including schema-validation for print schemas).
