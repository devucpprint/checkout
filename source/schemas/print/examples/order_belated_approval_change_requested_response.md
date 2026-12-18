# Belated Approval Change Requested Response

This example changes requested supplier-proof approval into a replacement-file modification.

<!-- highlight -->
```json
{
  "media": [
    {
      "type": "image",
      "url": "https://proofs.example.com/print/order-5006/line-1/supplier-proof.pdf"
    }
  ],
  "fulfillment": {
    "status": "processing"
  },
  "adjustments": [
    {
      "type": "modification_requested",
      "status": "pending"
    }
  ],
  "print_description": {
    "supplier_print_description": {
      "schema": "https://org.ucpprint.print/schemas/print/timing.json",
      "print_product": {
        "code": "proof_change_requested",
        "issued_at": "2026-12-18T19:30:00Z"
      },
      "print_upload": [
        {
          "url": "https://uploads.example.com/print/order-5006/line-1/modified-supplier-proof.pdf",
          "expires_at": "2026-12-18T19:45:00Z"
        }
      ]
    }
  }
}
```

The changed proof is awaiting buyer input and does not cancel the order.

