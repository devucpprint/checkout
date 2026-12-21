# Order Response

This example confirms print processing and associates the response with the candidate print namespace.

<!-- highlight -->
```json
{
  "print_description": {
    "schema": "https://schemas.cip4.org/xjdf/2.2/xjdf.json",
    "print_product": {
      "ProductList": {
        "Product": [
          {
            "ID": "a4-booklet",
            "DescriptiveName": "A4 Booklet - 130gsm",
            "ProductType": "Booklet",
            "IsRoot": true,
            "Intent": [
              {
                "Name": "LayoutIntent",
                "LayoutIntent": {
                  "NamedDimensions": "A4"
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
                  "MediaTypeDetails": "130gsm",
                  "Weight": 130
                }
              },
              {
                "Name": "BindingIntent",
                "BindingIntent": {
                  "BindingType": "SaddleStitch",
                  "BindingSide": "Left",
                  "BindingOrder": "Gathering"
                }
              }
            ]
          }
        ]
      }
    }
  }
}\n```

