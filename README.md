# Checkout

The Checkout team is developing print-specific extensions to the [Universal Commerce Protocol (UCP)](https://ucp.dev/latest/specification/overview/) to support the requirements of print procurement while remaining as simple and compatible with standard UCP as possible.

The print extension is being developed as a third-party extension to UCP under the `org.ucpprint.print` namespace, separate from the official UCP namespaces. It builds on and extends official UCP Shopping schemas published under ucp.dev. If adopted by the UCP governing body, the extension may transition to identifiers within the official UCP namespace (dev.ucp.*).

The approach builds on existing UCP capabilities for payment, delivery, discounts, and order status while addressing the following non-exclusive list of additional requirements:

- **Print file submission:** Uploading content files required for production, both during checkout as well as individually.

- **Preflight and approval:** Supporting file validation (preflight) and print approval as distinct workflow steps. This includes replacement of faulty content files.

- **Catalog discovery** flows covering search and lookup of print-capable products and variants.

- **References to buyer and supplier print descriptions**, including mutually exclusive configuration paths in the examples.

- **Cart and checkout** with print intent, upload targets/files, page mappings, and supplier presigned upload handling.

- **Quantity increments** with package/unit pricing behavior.

- **Order lifecycle coverage** with supplier/buyer line-item state progression and direct preflight rejection via UCP line-linked messages.

- **Belated supplier cancellation** represented as a completed line-item cancellation adjustment after initial acceptance, e.g. when a content file that failed preflight was not replaced in a timely manner.

The initiative recommends using the schemas currently defined in the repository [../product ](https://github.com/devucpprint/product)to describe product definitions.

For integration with production workflows, the initiative recommends using the CIP4 Exchange Job Definition Format (XJDF).

## Development Status

Development and prototyping are in progress. Prototype implementations, draft schemas, and supporting resources are being developed in repository branches and are available for review, discussion, and feedback.

These materials represent work in progress and are subject to change as the specifications and implementation requirements evolve.

### Prototype implementations

**Disclaimer:** The prototype implementations that are provided here are purely for illustrative purposes and not suitable for anything else but verifying the schemas and concepts provided here.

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
