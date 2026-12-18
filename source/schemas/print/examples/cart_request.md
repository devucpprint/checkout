# Cart Request

This example sends buyer artwork uploads and print intent in `buyer_print_description`.

<!-- highlight -->
```json
{
  "print_description": {
    "buyer_print_description": {
      "schema": "https://schemas.cip4.org/xjdf/2.2/xjdf.json",
      "print_upload": [
        {
          "url": "https://assets.example-print.com/uploads/line-1-full-product.pdf",
          "expires_at": "2026-12-31T23:59:59Z"
        }
      ],
      "print_product": {
        "Sides": "TwoSidedHeadToHead",
        "Quantity": 500
      }
    }
  }
}
```

