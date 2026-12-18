# Business Card Checkout Request

This example uses a print-specific buyer description to request business-card quantity pricing.

<!-- highlight -->
```json
{
  "print_description": {
    "buyer_print_description": {
      "schema": "https://vendor.example.com/schemas/print/business-card-pricing/1.0",
      "print_product": {
        "purchase_multiple": 50,
        "base_price": {
          "currency": "USD",
          "minor_units": 1000
        }
      }
    }
  }
}
```

