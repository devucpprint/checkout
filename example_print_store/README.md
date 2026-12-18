# Example UCP Print Store

Standalone demo print shop using only Python standard library and static HTML/CSS/JS.

## Run

```bash
python server.py
```

Server binds to `127.0.0.1:8765`.

Open:

- `http://127.0.0.1:8765/`
- `http://127.0.0.1:8765/print-extension`

## Endpoints

- `GET /.well-known/ucp`
- `GET /print-extension`
- `GET /schemas/print/print.json`
- `GET /schemas/print/types/<name>.json`
- `GET /api/catalog/search?query=`
- `POST /api/catalog/lookup`
- `POST /api/cart`
- `POST /api/checkout`
- `POST /api/checkout/complete`
- `POST /api/order/reject-demo`
- `POST /api/order/belated-cancel-demo`

## Notes

- `GET /.well-known/ucp` serves `ucp-profile.json` directly as a valid UCP business profile.
- The profile contains the Shopping service, the five Shopping capabilities, and the `org.ucpprint.print` extension.
- The print extension points to the local print specification and JSON schemas at `127.0.0.1:8765`.
- This is a demo implementation for UCP print-extension concepts.
- Upload URLs are mock/presigned-style placeholders for demonstration only.
- This is **not** a production upload, checkout, or payment service.
