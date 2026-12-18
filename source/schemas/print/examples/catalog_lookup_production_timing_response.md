# Catalog Lookup Production Timing Response

This example illustrates production fulfillment methods, available options, fees, and timing in a catalog lookup.

<!-- highlight -->
```json
{
  "fulfillment": {
    "methods": [
      {
        "type": "production",
        "options": [
          {
            "id": "opt-production-1-day",
            "fees": [
              {
                "type": "fee",
                "amount": 2000
              }
            ],
            "earliest_fulfillment_time": "2026-12-19T12:00:00Z",
            "latest_fulfillment_time": "2026-12-19T12:00:00Z"
          }
        ]
      }
    ]
  }
}
```

