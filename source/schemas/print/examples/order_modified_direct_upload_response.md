# Modified Direct Upload Response

This example reports print preflight issues and supplies a direct replacement upload.

<!-- highlight -->
```json
{
  "media": [
    {
      "type": "image",
      "url": "https://reports.example.com/preflight/order-5005/line-1/preflight-report.pdf"
    }
  ],
  "messages": [
    {
      "type": "warning",
      "code": "preflight_issue_missing_bleed"
    },
    {
      "type": "warning",
      "code": "preflight_issue_low_resolution"
    }
  ],
  "adjustments": [
    {
      "type": "modification_requested",
      "status": "pending"
    }
  ],
  "print_description": {
    "supplier_print_description": {
      "schema": "https://org.ucpprint.print/schemas/print/timing.json",
      "print_product": {
        "code": "modified_file_required_direct",
        "issued_at": "2026-12-18T19:13:45Z"
      },
      "print_upload": [
        {
          "url": "https://uploads.example.com/print/order-5005/line-1/modified-artwork.pdf",
          "expires_at": "2026-12-18T19:28:45Z"
        }
      ]
    }
  }
}
```

