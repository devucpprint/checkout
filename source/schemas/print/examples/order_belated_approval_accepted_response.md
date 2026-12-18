# Belated Approval Accepted Response

This example records completed proof approval and resumes production.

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
    "status": "in_production"
  },
  "adjustments": [
    {
      "type": "approval",
      "status": "completed",
      "description": "supplier_proof_approved"
    }
  ],
  "messages": [
    {
      "type": "info",
      "code": "supplier_proof_approved"
    }
  ]
}
```

Approved proof behavior changes fulfillment to `in_production`.

