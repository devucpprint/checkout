# Belated Approval Request

This example asks for approval of a supplier proof in a candidate print namespace.

<!-- highlight -->
```json
{
  "media": [
    {
      "type": "image",
      "url": "https://proofs.example.com/print/order-5006/line-1/supplier-proof.pdf",
      "name": "Supplier Proof"
    }
  ],
  "messages": [
    {
      "type": "warning",
      "code": "proof_approval_required"
    }
  ],
  "actions": {
    "org.ucpprint.print.proof.approve": [
      {
        "id": "approve-supplier-proof"
      }
    ]
  }
}
```

