# Rejected Direct Response

This example rejects a print order directly after preflight failures.

<!-- highlight -->
```json
{
  "media": [
    {
      "type": "image",
      "url": "https://reports.example.com/preflight/order-5005/line-1/preflight-report.pdf"
    }
  ],
  "fulfillment": {
    "status": "cancelled"
  },
  "messages": [
    {
      "type": "error",
      "code": "preflight_failed"
    },
    {
      "type": "warning",
      "code": "preflight_issue_missing_bleed"
    },
    {
      "type": "warning",
      "code": "preflight_issue_low_resolution"
    }
  ]
}
```

