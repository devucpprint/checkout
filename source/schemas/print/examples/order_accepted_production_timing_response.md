# Accepted Order Production Timing

This example selects production fulfillment options and shows their fees and timing.

<!-- highlight -->
```json
{
  "fulfillment": {
    "methods": [
      {
        "type": "production",
        "options": [
          {
            "id": "opt-production-7-day",
            "fees": [
              {
                "type": "fee",
                "amount": 0
              }
            ],
            "earliest_fulfillment_time": "2026-12-25T12:00:00Z",
            "latest_fulfillment_time": "2026-12-25T12:00:00Z"
          }
        ],
        "selected_option_id": "opt-production-7-day"
      }
    ]
  }
}
```

