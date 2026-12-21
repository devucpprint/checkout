# Catalog Search Response

This example shows supplier-provided print specifications for search results. Relevant print fields use `print_description` and `print_product`.

<!-- highlight -->
```json
{
  "print_description": {
    "schema": "https://schemas.cip4.org/xjdf/2.2/xjdf.json",
    "print_product": {
      "ProductList": {
        "Product": [
          {
            "ID": "a5-flyer",
            "DescriptiveName": "A5 Flyer - 170gsm",
            "ProductType": "Flyer",
            "IsRoot": true,
            "Intent": [
              {
                "Name": "LayoutIntent",
                "LayoutIntent": {
                  "NamedDimensions": "A5"
                }
              },
              {
                "Name": "ColorIntent",
                "ColorIntent": {
                  "SurfaceColor": [
                    {
                      "Surface": "Front",
                      "ColorsUsed": [
                        "C",
                        "M",
                        "Y",
                        "K"
                      ]
                    },
                    {
                      "Surface": "Back",
                      "ColorsUsed": [
                        "C",
                        "M",
                        "Y",
                        "K"
                      ]
                    }
                  ]
                }
              },
              {
                "Name": "MediaIntent",
                "MediaIntent": {
                  "MediaType": "Paper",
                  "MediaTypeDetails": "170gsm",
                  "Weight": 170
                }
              }
            ]
          }
        ]
      }
    }
  }
}\n```

