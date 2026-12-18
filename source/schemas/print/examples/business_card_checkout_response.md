# Business Card Checkout Response

This example returns business-card quantity pricing in a supplier print description.

<!-- highlight -->
```json
{
  "print_description": {
    "supplier_print_description": {
      "schema": "https://vendor.example.com/schemas/print/business-card-pricing/1.0",
      "print_product": {
        "tier_rule": "base + floor((quantity - 50)/50)*100",
        "purchase_multiple": 50,
        "base_price_minor_units": 1000
      }
    }
  }
}
```

