# Modified Upload Response

This example requests a replacement print file through `supplier_print_description.print_upload`.

<!-- highlight -->
```json
{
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
        "code": "modified_file_required",
        "issued_at": "2026-12-18T19:13:45Z"
      },
      "print_upload": [
        {
          "url": "https://uploads.example.com/print/order-5004/line-1/modified-artwork.pdf",
          "expires_at": "2026-12-18T19:28:45Z"
        }
      ]
    }
  }
}
```

The 15-minute upload request keeps the order processing; it is not cancelled or removed.

