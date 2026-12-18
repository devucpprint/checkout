# Cart Response

This example supplies supplier-managed upload targets and print specifications through `supplier_print_description`.

<!-- highlight -->
```json
{
  "print_description": {
    "supplier_print_description": {
      "schema": "https://schemas.cip4.org/xjdf/2.2/xjdf.json",
      "print_upload": [
        {
          "url": "https://uploads.example-print.com/presigned/cart-1001/line-1-cover.pdf",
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

