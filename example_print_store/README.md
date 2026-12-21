# Example UCP Print Store

Standalone demo print shop using only Python standard library and static HTML/CSS/JS.

This a simple demonstration framework used to provide a proof of concept.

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

## Named print stores

The server also exposes named stores on the same `127.0.0.1:8765` process:

- XJDF: `/xjdf-booklets`, `/xjdf-cards`, `/xjdf-flyers`, `/xjdf-mixed`
- PTPGE: `/ptpge-booklets`, `/ptpge-cards`, `/ptpge-flyers`, `/ptpge-mixed`
- Proprietary: `/proprietary-reuse`, `/proprietary-novel`
- Sticker stores: `/stickers-xjdf`, `/stickers-ptpge`, `/stickers-proprietary`

Each named store provides:

- `GET /<store>/`
- `GET /<store>/.well-known/ucp`
- `GET /api/<store>/catalog/search?query=`
- `POST /api/<store>/catalog/lookup`
- `POST /api/<store>/cart`
- `POST /api/<store>/checkout`
- `POST /api/<store>/checkout/complete`

The XJDF stores use `https://schemas.cip4.org/xjdf/2.2/xjdf.json`, PTPGE stores use
`https://ptpge.org/v1/schemas/product-description/1.schema.json`, proprietary-reuse uses
`https://example.local/schemas/print/item-spec/1.0`, and proprietary-novel uses
`https://example.local/schemas/print/proprietary-novel/1.0`.

The mixed catalogs `/xjdf-mixed` and `/ptpge-mixed` contain 120+ deterministically
generated catalog products (120 base product IDs, synthetic variants per product).
They use exactly these 10 product types: adhesive-bound books, saddle-stitched books,
business cards, flyers, stickers, posters, brochures, labels, postcards, and notebooks.
Book products independently expose cover media, cover color, cover finish, interior media,
and page count. Every generated product includes a direct `print_description`, as do each
generated variant and item.

The three sticker stores contain only self-adhesive stickers, with three variants each:

- `/stickers-xjdf`: circle/spot-color/vinyl, square/metallic/transparent, and
  die-cut/fluorescent/removable paper.
- `/stickers-ptpge`: rounded-rectangle/matte/polypropylene,
  oval/gloss/clear PET, and die-cut/holographic/recycled paper.
- `/stickers-proprietary`: heart/foil/vinyl, arch/glow-in-the-dark/fabric, and
  star/color-changing/kraft. Its print description schema is
  `https://example.local/schemas/print/sticker/1.0`.

## Merchant dispatcher

AI agents should query the dispatcher before selecting an individual named store:

- `GET /dispatcher/` — HTML dispatcher page
- `GET /dispatcher/profile` — ranking formula, routes, and discovered store profiles
- `POST /dispatcher/search` — JSON body `{ "query": "sticker", "intent_format": "XJDF", "limit": 10 }`
- `GET /dispatcher/search?query=sticker&intent_format=XJDF&limit=10`
- `GET /dispatcher/products?query=booklet&intent_format=PTPGE`
- `POST /dispatcher/reindex`
- `GET /dispatcher/stores`
- `POST /dispatcher/delegate` — JSON body `{ "store": "stickers-xjdf", "product_id": "stickers-xjdf-sticker-1", "action": "catalog_lookup", "payload": {} }`

The dispatcher performs store-specific discovery on startup or first request. For every
named store it reads `/<store>/.well-known/ucp`, then reads
`/api/<store>/catalog/search?query=` and indexes the store profile, products, variants,
and print descriptions in memory. An optional SQLite index is written to
`dispatcher.db`.

Search scores are transparent and use:

- query relevance: 50%
- intent format match: 20%
- stock/availability: 15%
- variant count: 10%
- profile freshness: 5%

Each result includes its numeric components, weighted score, and human-readable reasons.
`POST /dispatcher/delegate` proxies catalog lookup, cart, checkout, and checkout-complete
requests to the named store API. Unsupported actions return a store redirect URL and the
capability endpoint.

## Notes

- `GET /.well-known/ucp` serves `ucp-profile.json` directly as a valid UCP business profile.
- The profile contains the Shopping service, the five Shopping capabilities, and the `org.ucpprint.print` extension.
- The print extension points to the local print specification and JSON schemas at `127.0.0.1:8765`.
- This is a demo implementation for UCP print-extension concepts.
- Upload URLs are mock/presigned-style placeholders for demonstration only.
- This is **not** a production upload, checkout, or payment service.
