# Cart Request

This example sends buyer artwork uploads and print intent in `print_description`.

<!-- highlight -->
```json
{
  "print_description": {
    "schema": "https://schemas.cip4.org/xjdf/2.2/xjdf.json",
    "print_upload": [
      {
        "url": "https://assets.example-print.com/uploads/line-1-full-product.pdf",
        "expires_at": "2026-12-31T23:59:59Z"
      }
    ],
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

