<!--
   Copyright 2026 UCP Authors

   Licensed under the Apache License, Version 2.0 (the "License");
   you may not use this file except in compliance with the License.
   You may obtain a copy of the License at

       http://www.apache.org/licenses/LICENSE-2.0

   Unless required by applicable law or agreed to in writing, software
   distributed under the License is distributed on an "AS IS" BASIS,
   WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
   See the License for the specific language governing permissions and
   limitations under the License.
-->

# Print Extension (Draft)

## Overview

The Print Extension (`dev.ucp.print`) extends Shopping Cart, Checkout, and
Order with print-specific state while preserving core Shopping semantics:

- RFQ/quote packages with multiple quote options and delayed quote handling
- Binding and non-binding options, each with expiry
- Per-line print specification in either compact UCP JSON or XJDF JSON
- Canonical Shopping quantity and unit-price semantics on quote lines
- Artwork/content delivery metadata (`add`/`replace`, before/after order)
- Proof/preflight requirements and approval linkage to content artifacts
- Post-checkout printer confirmation/refusal and production milestones

This extension is intentionally additive: non-print lines can coexist in the
same cart/checkout/order and simply omit `line_items[].print`.

!!! warning "Draft status and conformance risk"
    This is a draft implementation. New core capabilities/endpoints require an
    approved UCP Enhancement Proposal. Canonical XJDF 2.3 JSON schema
    validation is not provided in this repository, and this extension does not
    assert formal UCP approval or official PrintTalk wire conformance.

## Discovery

Businesses advertise support with a capability entry:
```json
{
  "ucp": {
    "version": "2026-08-25",
    "capabilities": {
      "dev.ucp.print": [
        {
          "version": "2026-08-25",
          "extends": [
            "dev.ucp.shopping.cart",
            "dev.ucp.shopping.checkout",
            "dev.ucp.shopping.order"
          ],
          "spec": "https://github.com/devucpprint/checkout/blob/preliminary/prototype/1/docs/specification/print/index.md",
          "schema": "https://raw.githubusercontent.com/devucpprint/checkout/preliminary/prototype/1/source/schemas/print/print.json"
        }
      ]
    }
  }
}
```

## Schema

### Extension fields

The extension overlays are defined in [`source/schemas/print/print.json`](../../../source/schemas/print/print.json).

### Entities

#### Quote Request (RFQ)

See [`source/schemas/print/types/quote_request.json`](../../../source/schemas/print/types/quote_request.json).

#### Quote Package

See [`source/schemas/print/types/quote_package.json`](../../../source/schemas/print/types/quote_package.json).

#### Quote Option

See [`source/schemas/print/types/quote_option.json`](../../../source/schemas/print/types/quote_option.json).

#### Quote Line Item

See [`source/schemas/print/types/quote_line_item.json`](../../../source/schemas/print/types/quote_line_item.json).

#### Print Line Item Metadata

See [`source/schemas/print/types/line_item_print.json`](../../../source/schemas/print/types/line_item_print.json).

#### Product Specification

See [`source/schemas/print/types/product_specification.json`](../../../source/schemas/print/types/product_specification.json).

#### Content Delivery

See [`source/schemas/print/types/content_delivery.json`](../../../source/schemas/print/types/content_delivery.json).

#### Content Check Requirement

See [`source/schemas/print/types/content_check_requirement.json`](../../../source/schemas/print/types/content_check_requirement.json).

#### Order Print Workflow State

See [`source/schemas/print/types/order_print_state.json`](../../../source/schemas/print/types/order_print_state.json).

## Normative lifecycle

### 1) RFQ request model and delayed quote lifecycle

- A dedicated RFQ model is represented by `print.rfq` (`quote_request`), with:
  - response `id` (business RFQ identifier)
  - optional `correlation_id`
  - per-line `line_items[].specification`
  - per-line Shopping identity (`line_items[].line_item_id` + optional
    `line_items[].item`, where `item.id` is product identity; request
    projections may carry only `item.id`)
  - optional per-line Shopping-style `line_items[].selected_options[]` for
    requested product attribute selections
  - `response_mode` (`immediate` or `delayed`)
  - delayed polling (`poll_after_seconds`) and/or callback contract
    (`notification`)
- RFQ status is explicit (`requested`, `pending`, `quoted`, `refused`,
  `invalidated`, `expired`, `canceled`).
- When status is `quoted`, `options[]` is required and can contain multiple
  alternatives, including delayed-returned options.
- Retry metadata is tracked under `rfq.retry`.

### 2) Quote package and selection

- A quote package can return multiple `options[]`, each with package totals and
  per-line breakdown.
- `options[].totals` are package-level totals. Implementations MUST NOT assume
  uniform per-line allocation unless explicit per-line pricing/totals are provided.
- `binding` and non-binding (`binding: false`) options can coexist.
- Every option has `expires_at`.
- Selection is represented by:
  - `selected_option_id` (selection pointer)
  - `selected_option` (authoritative selected snapshot)
- At runtime, `selected_option` MUST exactly match the authoritative offered
  `options[]` member referenced by `selected_option_id`, including quote terms,
  product identity (`item.id`), and all selected option labels/IDs as applicable.
  If any mismatch is found, the Business MUST reject completion or require
  requote; silent acceptance is forbidden.
- `selected_option_id` / `selected_option` are prohibited when package status
  is `invalidated`, `expired`, `refused`, `not_requested`, or `pending`.
- `invalidated_by` is required when package status is `invalidated`.

### 3) Checkout gating (print-present only)

- Checkout gating is enforced only when checkout has at least one print line
  (`line_items[]` entry containing `print`).
- For statuses `ready_for_complete`, `complete_in_progress`, and `completed`,
  print-present checkouts must have:
  - `print.status = "selected"`
  - `print.selected_option_id`
  - `print.selected_option` with `binding = true`
  - `print.options`
- Ordinary non-print checkouts remain valid without a `print` package.

### 4) Print quantity and unit-price contract

- Shopping `line_items[].quantity` is the canonical quantity step count.
- Sale basis is expressed with Shopping `item.quantity_unit`.
- Unit pricing uses canonical Shopping `item.unit_price` (with `measure` and
  `reference`) when pricing basis differs from sale basis.
- On Platform requests, omitted `item.quantity_unit` makes no assertion.
- On authoritative Business responses, omitted `item.quantity_unit` encodes
  the default each identity (`C62`, scale 0).
- Identity is intentionally split by scope and MUST NOT be conflated:
  - `quote_line_item.id` = quote-line identity
  - `quote_line_item.line_item_id` = Shopping cart/checkout line identity
  - `quote_line_item.item.id` = product identity (for example SKU/variant)
- Quote lines provide:
  - optional Shopping `item` snapshot for product identity/sale basis/pricing
  - optional `selected_options[]` (Shopping `selected_option`) for the concrete
    product attribute selections this quote line is priced for
  - optional `product_options[]` (Shopping `product_option` +
    `option_value`) for selectable print attributes (for example stock/finish)
- `quote_line_item_id` on `line_items[].print` binds a selected quote-line
  record back to item-level print metadata.

### 5) Content delivery, reassessment, and approvals

- Content can be delivered before or after order (`delivery_timing`).
- Content updates use `update_method` = `add` or `replace`.
- `replace` requires replacement identity (`replaces_artifact_id`,
  `replaces_content_version`) and enforces production hold
  (`production_hold_required = true`) until reassessment is resolved.
- Artifact identity is explicit (`artifact_id`, optional checksum).
- Upload/transport details are provider-specific (`provider_tool`, `asset_uri`);
  this extension does not define a universal upload API.
- Proof/preflight requirements are represented in `content_checks`.
- Approval state includes explicit proof/artwork linkage
  (`proof_artifact_id`, `approved_artifact_id`,
  `last_approved_content_version`).
- If approval moves to `invalidated`, production hold is mandatory in schema.

### 6) Completed checkout vs printer confirmation

Shopping `checkout.status = "completed"` means checkout completion succeeded.
It does **not** imply final printer acceptance. Printer acceptance/refusal is
tracked on the resulting order under:

- `print.printer_confirmation.status` (`pending`, `confirmed`, `refused`)
- `print.production.milestones[]` for progress detail

### 7) Cancellation and post-checkout outcomes

- Cancellation is request/response workflow state on the order:
  `print.cancellation.status`.
- Businesses may accept or refuse cancellation requests.
- Standard production milestones are supported by open, printer-defined
  milestone `type` values.

## Draft workflow service contracts

This draft includes companion workflow service contracts under:

- `source/services/print/mcp.openrpc.json`
- `source/services/print/rest.openapi.json`

These are intentionally extension-scoped and use discovery-compatible endpoint
patterns. They define actionable interfaces for:

- RFQ initiation and polling
- artwork/content submission (including replacement)
- proof approval/rejection submission
- post-order cancellation requests

They are not claimed as standard UCP core service APIs.

## Constraints and failure behavior

JSON Schema can enforce shape constraints, including:

- exactly one product representation (`compact` xor `xjdf`) with explicit
  discriminator (`format`)
- print-present checkout gate requirements
- selected-state vs invalidated/expired quote shape rules
- integer run/copy counters where represented
- replacement-content hold requirements and approved/invalidated proof linkage

JSON Schema cannot enforce cross-request/time/business rules. Implementations
MUST enforce these at runtime, including:

- option membership and identity binding:
  - `selected_option_id` must match one `options[].id`
  - `selected_option.id` must match `selected_option_id`
  - selected option snapshots must preserve authoritative offered terms and
    identity, not only IDs (`item.id`, option names, labels, and IDs when present)
  - when quote-line `selected_options[].id` is present **and** the quote-line
    provides corresponding `product_options[]` values for that option, the
    selected id must match a `product_options[].values[].id` for that line and
    the selected label must match the authoritative offered label
  - every print line must be covered by selected option line coverage
- quote expiry and invalidation:
  - reject expired quotes at transaction time
  - invalidate selected quote when quote inputs change
- quote completeness and atomic completion:
  - all required print lines/options must be present at completion time
  - complete checkout atomically against selected quote snapshot
- delayed async handling:
  - poll/callback race handling and retries/idempotency
  - stale callback suppression using correlation ids/revisions
- numeric/business reconciliation:
  - if multiple fields encode the same print attribute (for example
    `selected_options[]`, compact fields, and externally referenced XJDF terms),
    implementations MUST fail or request clarification on mismatch; they MUST
    NOT silently prefer one source
- timestamp comparisons and cross-reference checks that JSON Schema cannot
  express (`expires_at` vs now, cross-array identity joins, etc.)

## Example

=== "Capability + workflow service discovery (draft)"
    ```json
    {
      "ucp": {
        "version": "2026-08-25",
        "capabilities": {
          "dev.ucp.print": [
            {
              "version": "2026-08-25",
              "extends": [
                "dev.ucp.shopping.cart",
                "dev.ucp.shopping.checkout",
                "dev.ucp.shopping.order"
              ],
              "spec": "https://github.com/devucpprint/checkout/blob/preliminary/prototype/1/docs/specification/print/index.md",
              "schema": "https://raw.githubusercontent.com/devucpprint/checkout/preliminary/prototype/1/source/schemas/print/print.json"
            }
          ]
        },
        "services": {
          "dev.ucp.print.workflow": [
            {
              "version": "2026-08-25",
              "transport": "mcp",
              "endpoint": "https://print.example.com/ucp/mcp",
              "schema": "https://raw.githubusercontent.com/devucpprint/checkout/preliminary/prototype/1/source/services/print/mcp.openrpc.json",
              "spec": "https://github.com/devucpprint/checkout/blob/preliminary/prototype/1/docs/specification/print/index.md"
            },
            {
              "version": "2026-08-25",
              "transport": "rest",
              "endpoint": "https://print.example.com/ucp",
              "schema": "https://raw.githubusercontent.com/devucpprint/checkout/preliminary/prototype/1/source/services/print/rest.openapi.json",
              "spec": "https://github.com/devucpprint/checkout/blob/preliminary/prototype/1/docs/specification/print/index.md"
            }
          ]
        }
      }
    }
    ```

=== "Checkout response with print quote package"
    ```json
    {
      "ucp": { ... },
      "id": "chk_123",
      "status": "ready_for_complete",
      "currency": "USD",
      "line_items": [
        {
          "id": "li_business_card",
          "quantity": 2,
          "item": {
            "id": "sku_cards_16pt",
            "title": "Business Cards",
            "price": 2500,
            "quantity_unit": {
              "unit": "C62",
              "display_text": "each"
            },
            "unit_price": {
              "amount": 2500,
              "currency": "USD",
              "measure": {
                "unit": "C62",
                "display_text": "each",
                "value": 1
              },
              "reference": {
                "unit": "C62",
                "display_text": "each",
                "value": 1
              }
            }
          },
          "totals": [{ "type": "total", "amount": 5000 }],
          "print": {
            "specification": {
              "format": "compact",
              "compact": {
                "copies": 500,
                "dimensions_mm": { "width": 89, "height": 51 },
                "pages": 2,
                "media": "16pt matte",
                "color": { "mode": "cmyk", "sides": "two_sided" },
                "finishing": ["trim"]
              }
            },
            "content": {
              "delivery_timing": "before_order",
              "update_method": "add",
              "content_version": "art-v1",
              "artifact_id": "provider-asset-001"
            },
            "content_checks": {
              "preflight_required": true,
              "proof_required": true,
              "proof_timing": "before_order",
              "approval_status": "approved",
              "approved_artifact_id": "provider-asset-001",
              "last_approved_content_version": "art-v1",
              "approval_required_for_production": true
            }
          }
        }
      ],
      "totals": [
        { "type": "subtotal", "amount": 5000 },
        { "type": "total", "amount": 5000 }
      ],
      "links": [{ "type": "terms_of_service", "url": "https://printer.example/terms" }],
      "print": {
        "status": "selected",
        "response_mode": "delayed",
        "required_for_complete": true,
        "selected_option_id": "quote_opt_bind_1",
        "selected_option": {
          "id": "quote_opt_bind_1",
          "title": "Standard Production",
          "binding": true,
          "expires_at": "2026-12-15T12:00:00Z",
          "totals": [
            { "type": "subtotal", "amount": 5000 },
            { "type": "total", "amount": 5000 }
          ],
          "line_items": [
            {
              "id": "qli_1",
              "line_item_id": "li_business_card",
              "item": {
                "id": "sku_cards_16pt",
                "title": "Business Cards",
                "price": 2500,
                "quantity_unit": {
                  "unit": "C62",
                  "display_text": "each"
                },
                "unit_price": {
                  "amount": 2500,
                  "currency": "USD",
                  "measure": {
                    "unit": "C62",
                    "display_text": "each",
                    "value": 1
                  },
                  "reference": {
                    "unit": "C62",
                    "display_text": "each",
                    "value": 1
                  }
                }
              },
              "selected_options": [
                { "name": "Stock", "id": "stock_16pt_matte", "label": "16pt matte" },
                { "name": "Sides", "label": "Two-sided" }
              ],
              "product_options": [
                {
                  "name": "Stock",
                  "values": [
                    { "id": "stock_14pt_gloss", "label": "14pt gloss" },
                    { "id": "stock_16pt_matte", "label": "16pt matte" }
                  ]
                }
              ]
            }
          ]
        },
        "options": [
          {
            "id": "quote_opt_bind_1",
            "title": "Standard Production",
            "binding": true,
            "expires_at": "2026-12-15T12:00:00Z",
            "totals": [
              { "type": "subtotal", "amount": 5000 },
              { "type": "total", "amount": 5000 }
            ],
            "line_items": [
              {
                "id": "qli_1",
                "line_item_id": "li_business_card",
                "item": {
                  "id": "sku_cards_16pt",
                  "title": "Business Cards",
                  "price": 2500,
                  "quantity_unit": {
                    "unit": "C62",
                    "display_text": "each"
                  },
                  "unit_price": {
                    "amount": 2500,
                    "currency": "USD",
                    "measure": {
                      "unit": "C62",
                      "display_text": "each",
                      "value": 1
                    },
                    "reference": {
                      "unit": "C62",
                      "display_text": "each",
                      "value": 1
                    }
                  }
                },
                "selected_options": [
                  { "name": "Stock", "id": "stock_16pt_matte", "label": "16pt matte" },
                  { "name": "Sides", "label": "Two-sided" }
                ],
                "product_options": [
                  {
                    "name": "Stock",
                    "values": [
                      { "id": "stock_14pt_gloss", "label": "14pt gloss" },
                      { "id": "stock_16pt_matte", "label": "16pt matte" }
                    ]
                  }
                ]
              }
            ]
          }
        ]
      }
    }
    ```

=== "RFQ response with delayed status + multi-option package"
    ```json
    {
      "id": "rfq_123",
      "correlation_id": "corr_abc",
      "checkout_id": "chk_123",
      "status": "quoted",
      "response_mode": "delayed",
      "poll_after_seconds": 30,
      "line_items": [
        {
          "line_item_id": "li_business_card",
          "item": {
            "id": "sku_cards_16pt",
            "title": "Business Cards",
            "price": 2500
          },
          "selected_options": [
            { "name": "Stock", "id": "stock_16pt_matte", "label": "16pt matte" }
          ],
          "specification": {
            "format": "compact",
            "compact": {
              "copies": 500,
              "dimensions_mm": { "width": 89, "height": 51 },
              "pages": 2,
              "media": "16pt matte",
              "color": { "mode": "cmyk" }
            }
          }
        }
      ],
      "retry": {
        "attempt": 1,
        "max_attempts": 3
      },
      "options": [
        {
          "id": "quote_opt_bind_1",
          "binding": true,
          "expires_at": "2026-12-15T12:00:00Z",
          "totals": [
            { "type": "subtotal", "amount": 5000 },
            { "type": "total", "amount": 5000 }
          ],
          "line_items": [
            {
              "id": "qli_1",
              "line_item_id": "li_business_card",
              "item": {
                "id": "sku_cards_16pt",
                "title": "Business Cards",
                "price": 2500,
                "quantity_unit": {
                  "unit": "C62",
                  "display_text": "each"
                },
                "unit_price": {
                  "amount": 2500,
                  "currency": "USD",
                  "measure": {
                    "unit": "C62",
                    "display_text": "each",
                    "value": 1
                  },
                  "reference": {
                    "unit": "C62",
                    "display_text": "each",
                    "value": 1
                  }
                }
              },
              "selected_options": [
                { "name": "Stock", "id": "stock_16pt_matte", "label": "16pt matte" }
              ]
            }
          ]
        },
        {
          "id": "quote_opt_bind_delayed",
          "binding": false,
          "expires_at": "2026-12-12T12:00:00Z",
          "totals": [
            { "type": "subtotal", "amount": 4700 },
            { "type": "total", "amount": 4700 }
          ],
          "line_items": [
            {
              "id": "qli_2",
              "line_item_id": "li_business_card",
              "item": {
                "id": "sku_cards_16pt",
                "title": "Business Cards",
                "price": 2350,
                "quantity_unit": {
                  "unit": "C62",
                  "display_text": "each"
                },
                "unit_price": {
                  "amount": 2350,
                  "currency": "USD",
                  "measure": {
                    "unit": "C62",
                    "display_text": "each",
                    "value": 1
                  },
                  "reference": {
                    "unit": "C62",
                    "display_text": "each",
                    "value": 1
                  }
                }
              },
              "selected_options": [
                { "name": "Stock", "id": "stock_16pt_matte", "label": "16pt matte" }
              ]
            }
          ]
        }
      ]
    }
    ```

=== "Order response pending printer confirmation"
    ```json
    {
      "ucp": { ... },
      "id": "ord_123",
      "checkout_id": "chk_123",
      "permalink_url": "https://printer.example/orders/ord_123",
      "line_items": [
        {
          "id": "li_business_card",
          "item": {
            "id": "sku_cards_16pt",
            "title": "Business Cards",
            "price": 2500
          },
          "quantity": { "original": 2, "total": 2, "fulfilled": 0 },
          "status": "processing",
          "totals": [{ "type": "total", "amount": 5000 }],
          "print": {
            "specification": {
              "format": "xjdf",
              "xjdf": {
                "version": "2.3",
                "document_uri": "https://printer.example/xjdf/job-123.json"
              }
            }
          }
        }
      ],
      "fulfillment": { "expectations": [], "events": [] },
      "currency": "USD",
      "totals": [
        { "type": "subtotal", "amount": 5000 },
        { "type": "total", "amount": 5000 }
      ],
      "print": {
        "selected_quote": {
          "id": "quote_opt_bind_1",
          "binding": true,
          "expires_at": "2026-12-15T12:00:00Z"
        },
        "printer_confirmation": {
          "status": "pending"
        },
        "production": {
          "blocked_reasons": ["proof_pending"],
          "milestones": [
            {
              "id": "ms_prepress",
              "type": "prepress",
              "status": "pending"
            }
          ]
        },
        "cancellation": {
          "status": "not_requested"
        }
      }
    }
    ```
