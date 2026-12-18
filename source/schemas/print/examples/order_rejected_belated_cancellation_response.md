# Rejected Belated Cancellation Response

This example shows preflight failure discovered after acceptance, followed by cancellation.

<!-- highlight -->
```json
{
  "media": [
    {
      "type": "image",
      "url": "https://reports.example.com/preflight/order-5003/line-1/preflight-report.pdf"
    }
  ],
  "fulfillment": {
    "status": "cancelled"
  },
  "messages": [
    {
      "type": "error",
      "code": "preflight_failed_after_acceptance"
    },
    {
      "type": "warning",
      "code": "belated_supplier_cancellation"
    }
  ],
  "adjustments": [
    {
      "type": "cancellation",
      "status": "completed"
    }
  ]
}
```

