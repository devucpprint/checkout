# checkout
A minimalistic print extension for the Universal Commerce Protocol (UCP), designed to enable print-specific transactions while remaining as small and compatible as possible.

The print extension is candidate metadata: `org.ucpprint.print` is its active custom namespace and is separate from official UCP Shopping namespaces. It composes official UCP Shopping schemas under `ucp.dev` and may migrate to official UCP identifiers if adopted.

## Enabled transactions

- Catalog discovery flows covering search and lookup of print-capable products and variants.
- Buyer and supplier print descriptions, including mutually exclusive configuration paths in the examples.
- Cart and checkout with print intent, upload targets/files, page mappings, and supplier presigned upload handling.
- UCP quantity increments with package/unit pricing behavior, including the business-card pricing example.
- Order lifecycle coverage with supplier/buyer line-item state progression and direct preflight rejection via UCP line-linked messages.
- Belated supplier cancellation represented as a completed line-item cancellation adjustment after initial acceptance.

