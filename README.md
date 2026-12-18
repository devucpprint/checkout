# checkout
Developing print-specific extensions to the Universal Commerce Protocol (UCP) to support the requirements of print procurement.
This is currently a strawman proposal; work is in progress, and the content is subject to change.

## Print checkout extension contents

- `source/schemas/print/`: print extension schemas, type schemas, and fixture tests.
- `source/services/print/`: draft REST (OpenAPI) and MCP (OpenRPC) workflow contracts.
- `docs/specification/print/index.md`: standalone print extension specification text and examples.
- `scripts/test_print_extension_qm.py`: focused validation tests for schemas/services.

Standard UCP shopping/common references are pinned to `https://ucp.dev/2026-08-25/schemas/...`.

## Print schema overview (`source/schemas/print`)

- `print.json`: root print extension schema that composes Shopping cart/checkout/order and adds print quote package state, line-item print metadata, and order print workflow state.
- `types/content_check_requirement.json`: preflight/proof requirements and approval state for a print line, including hold/approval constraints for production.
- `types/content_delivery.json`: artwork/content delivery metadata (timing, versioning, replace/add semantics, reassessment, and intake status).
- `types/line_item_print.json`: per-line print payload tying together product specification, content delivery/check states, and selected quote line linkage.
- `types/order_print_state.json`: post-checkout order workflow state for selected quote snapshot, printer confirmation, cancellation, and production milestones/blocks.
- `types/product_specification.json`: product print specification model requiring exactly one format (`compact` or `xjdf`) with format-specific validation.
- `types/quote_line_item.json`: quoted line-level data mapping a Shopping line to quoted item/options and optional line totals.
- `types/quote_option.json`: one quote option with binding/expiry, package totals, and required quoted line breakdown.
- `types/quote_package.json`: cart/checkout quote package lifecycle state, RFQ linkage, offered options, selected option snapshot, and invalidation metadata.
- `types/quote_request.json`: standalone RFQ request/response contract for immediate or delayed quoting, including line specs, polling/callback metadata, retries, and returned options.

## Print demo server

See [`server/README.md`](server/README.md) for running, Docker, Cloud Run deployment, and CI details (including schema-validation for print schemas).
