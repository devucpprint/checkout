<<<<<<< HEAD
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
=======
# Checkout

The Checkout team is developing print-specific extensions to the [Universal Commerce Protocol (UCP)](https://ucp.dev/latest/specification/overview/) to support the requirements of print procurement.

The approach builds on existing UCP capabilities for payment, delivery, discounts, and order status while addressing four additional requirements:

- **Print file submission:** Uploading files required for production.
- **Preflight and approval:** Supporting file validation, proofing, and print approval as distinct workflow steps.
- **Production terms:** Communicating print-specific production conditions, such as quantity tolerances.
- **Price confirmation:** Confirming the final price for the selected product configuration.

For integration with production workflows, the initiative recommends using the CIP4 Exchange Job Definition Format (XJDF).

## Development Status

Development and prototyping are in progress. Prototype implementations, draft schemas, and supporting resources are being developed in repository branches and are available for review, discussion, and feedback.

These materials represent work in progress and are subject to change as the specifications and implementation requirements evolve.

## Contributing

This project is open to contributions from the broader technical community. Formal participation in the Agentic Print Industry Coalition is not required to contribute.

We welcome developers, technical experts, print service providers, and other interested parties to engage in discussions, report issues, propose enhancements, and contribute to the development of specifications, software, documentation, and supporting resources.

Before contributing, please start a conversation with the project maintainers through GitHub Issues or Discussions. All Pull Requests should reference an existing Issue.

See the [Contribution Guidelines](CONTRIBUTING.md) for more information on how to contribute.

> [!IMPORTANT]
> **Interim Contribution and Licensing Notice**
>
> The Agentic Print Industry Coalition is an open initiative committed to the collaborative development and open publication of technical specifications, software, documentation, and supporting resources.
>
> While the Agentic Print Industry Coalition has not yet adopted a formal Contributor License Agreement (CLA) or project licensing policy, all contributions to its technical projects should be made with the understanding that these projects are intended to be released under open licensing terms and, where appropriate, contributed to the Universal Commerce Protocol (UCP) under the Apache License, Version 2.0.
>
> Contributors should only submit materials that they have the authority to make available under such terms.
>
> Contributions may be subject to additional licensing and Contributor License Agreement requirements once these policies have been formally adopted.
>>>>>>> 2277c0f (Add Checkout README and contribution guidelines)
