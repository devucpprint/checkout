# Catalog Search Response

This example shows supplier-provided print specifications for search results. Relevant print fields use `supplier_print_description` and `print_product`.

<!-- highlight -->
```json
{
  "print_description": {
    "supplier_print_description": {
      "schema": "https://schemas.cip4.org/xjdf/2.2/xjdf.json",
      "print_product": {
        "ProductIntent": "Commercial",
        "ColorIntent": "CMYK"
      }
    }
  }
}
```

