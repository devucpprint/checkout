# UCP Print Demo Server

Demo FastAPI/Uvicorn server for UCP shopping + print workflow prototyping. State is in-memory only and resets on restart/scale-to-zero.

## Run locally

From `server/`:

```bash
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell
# .\.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
pip install -r requirements.txt
python -m app
```

Server listens on `0.0.0.0:$PORT` (default `8080`).

## Environment variables (`app/config.py`)

- `PORT` (default: `8080`)
- `PUBLIC_BASE_URL` (optional; overrides discovery base URL)
- `CATALOG_CSV` (default: `data/products.csv`, resolved relative to `server/` when not absolute)
- `AUTO_APPROVE_PROOFS` (default: `false`)
- `STATE_TTL_SECONDS` (default: `3600`)
- `STATE_MAX_RECORDS` (default: `2000`)

## Endpoints

Health + discovery:

- `GET /healthz`
- `GET /.well-known/ucp`

REST base path: `{base}/ucp`

- `POST /ucp/checkout-sessions`
- `GET /ucp/checkout-sessions/{id}`
- `PUT /ucp/checkout-sessions/{id}`
- `POST /ucp/checkout-sessions/{id}/complete`
- `POST /ucp/checkout-sessions/{id}/cancel`
- `GET /ucp/orders/{id}`
- `POST /ucp/print/quote-requests`
- `GET /ucp/print/quote-requests/{id}`
- `POST /ucp/orders/{order_id}/print/line-items/{line_item_id}/content`
- `POST /ucp/orders/{order_id}/print/line-items/{line_item_id}/proof-approvals`
- `POST /ucp/orders/{order_id}/print/cancellation`

MCP JSON-RPC endpoint:

- `POST /ucp/mcp`

## Required REST headers

All REST requests:

- `Request-Id: <uuid>`
- `UCP-Agent: profile="https://platform.example/.well-known/ucp"`

Mutating requests (`POST`/`PUT`):

- `Idempotency-Key: <uuid>`
- `Content-Type: application/json`

## Product catalog CSV and pricing

Default catalog: `data/products.csv`.

Header:

```csv
product_id,product_title,description,option_id,option_label,width_mm,height_mm,pages,media,color,price_1,price_100,price_1000,currency
```

Current rows are all `EUR`.

Rules:

- One row = one priced option.
- Same `product_id` across rows = one product with multiple options.
- `price_1`, `price_100`, `price_1000` are totals in minor units.
- Allowed copies: `1`, `100`, `1000`, or multiples of `1000`.
- RFQ generates `Standard` and `Express` quote options; `Express` is `+25%`.

Current IDs from CSV:

- `flyer`: `flyer_135gsm`, `flyer_170gsm`
- `business_cards`: `cards_16pt`, `cards_18pt`
- `brochure`: `brochure_100lb`

## Full REST walkthrough (bash + curl)

> Requires `jq` for extracting IDs.

```bash
BASE_URL="http://localhost:8080"
REQ_ID() { python -c 'import uuid; print(uuid.uuid4())'; }
IDEMP() { python -c 'import uuid; print(uuid.uuid4())'; }
UCP_AGENT='profile="https://platform.example/.well-known/ucp"'

# 0) Health + discovery
curl -s "$BASE_URL/healthz"
curl -s "$BASE_URL/.well-known/ucp"

# 1) Create checkout (cancel scenario)
CHK_CANCEL=$(curl -s -X POST "$BASE_URL/ucp/checkout-sessions" \
  -H "Request-Id: $(REQ_ID)" \
  -H "UCP-Agent: $UCP_AGENT" \
  -H "Idempotency-Key: $(IDEMP)" \
  -H "Content-Type: application/json" \
  -d '{
    "line_items": [{
      "id": "li_cancel",
      "item": {"id": "flyer"},
      "quantity": 1,
      "print": {
        "specification": {
          "format": "compact",
          "compact": {
            "copies": 100,
            "dimensions_mm": {"width": 148, "height": 210},
            "pages": 2,
            "media": "coated_135gsm",
            "color": {"mode": "cmyk"}
          }
        }
      }
    }]
  }' | jq -r '.id')

curl -s -X POST "$BASE_URL/ucp/checkout-sessions/$CHK_CANCEL/cancel" \
  -H "Request-Id: $(REQ_ID)" \
  -H "UCP-Agent: $UCP_AGENT" \
  -H "Idempotency-Key: $(IDEMP)"

# 2) Create checkout (main order flow)
CHK_ID=$(curl -s -X POST "$BASE_URL/ucp/checkout-sessions" \
  -H "Request-Id: $(REQ_ID)" \
  -H "UCP-Agent: $UCP_AGENT" \
  -H "Idempotency-Key: $(IDEMP)" \
  -H "Content-Type: application/json" \
  -d '{
    "line_items": [{
      "id": "li_flyer",
      "item": {"id": "flyer"},
      "quantity": 2,
      "print": {
        "specification": {
          "format": "compact",
          "compact": {
            "copies": 1000,
            "dimensions_mm": {"width": 148, "height": 210},
            "pages": 2,
            "media": "coated_135gsm",
            "color": {"mode": "cmyk"}
          }
        }
      }
    }]
  }' | jq -r '.id')

# 3) Create RFQ (response_mode immediate)
RFQ_ID=$(curl -s -X POST "$BASE_URL/ucp/print/quote-requests" \
  -H "Request-Id: $(REQ_ID)" \
  -H "UCP-Agent: $UCP_AGENT" \
  -H "Idempotency-Key: $(IDEMP)" \
  -H "Content-Type: application/json" \
  -d "{
    \"response_mode\": \"immediate\",
    \"checkout_id\": \"$CHK_ID\",
    \"line_items\": [{
      \"line_item_id\": \"li_flyer\",
      \"item\": {\"id\": \"flyer\"},
      \"selected_options\": [{\"id\": \"flyer_135gsm\", \"label\": \"135gsm gloss\"}],
      \"specification\": {
        \"format\": \"compact\",
        \"compact\": {
          \"copies\": 1000,
          \"dimensions_mm\": {\"width\": 148, \"height\": 210},
          \"pages\": 2,
          \"media\": \"coated_135gsm\",
          \"color\": {\"mode\": \"cmyk\"}
        }
      }
    }]
  }" | jq -r '.id')

# 4) Get RFQ and select Express option
curl -s "$BASE_URL/ucp/print/quote-requests/$RFQ_ID" \
  -H "Request-Id: $(REQ_ID)" \
  -H "UCP-Agent: $UCP_AGENT"

SELECTED_OPTION_ID=$(curl -s "$BASE_URL/ucp/print/quote-requests/$RFQ_ID" \
  -H "Request-Id: $(REQ_ID)" \
  -H "UCP-Agent: $UCP_AGENT" | jq -r '.options[] | select(.title=="Express") | .id')

# 5) Update checkout with selected quote option
curl -s -X PUT "$BASE_URL/ucp/checkout-sessions/$CHK_ID" \
  -H "Request-Id: $(REQ_ID)" \
  -H "UCP-Agent: $UCP_AGENT" \
  -H "Idempotency-Key: $(IDEMP)" \
  -H "Content-Type: application/json" \
  -d "{\"print\":{\"selected_option_id\":\"$SELECTED_OPTION_ID\"}}"

# 6) Complete checkout using demo payment instrument
ORDER_ID=$(curl -s -X POST "$BASE_URL/ucp/checkout-sessions/$CHK_ID/complete" \
  -H "Request-Id: $(REQ_ID)" \
  -H "UCP-Agent: $UCP_AGENT" \
  -H "Idempotency-Key: $(IDEMP)" \
  -H "Content-Type: application/json" \
  -d '{
    "payment": {
      "instruments": [{"id": "pi_demo", "handler_id": "demo", "type": "demo"}]
    }
  }' | jq -r '.order.id')

# 7) Get order
curl -s "$BASE_URL/ucp/orders/$ORDER_ID" \
  -H "Request-Id: $(REQ_ID)" \
  -H "UCP-Agent: $UCP_AGENT"

# 8) Submit artwork/content (spoofed upload)
curl -s -X POST "$BASE_URL/ucp/orders/$ORDER_ID/print/line-items/li_flyer/content" \
  -H "Request-Id: $(REQ_ID)" \
  -H "UCP-Agent: $UCP_AGENT" \
  -H "Idempotency-Key: $(IDEMP)" \
  -H "Content-Type: application/json" \
  -d '{
    "delivery_timing": "after_order",
    "update_method": "add",
    "content_version": "v1",
    "artifact_id": "art-demo-1",
    "asset_uri": "https://cdn.example.com/art-demo-1.pdf"
  }'

# 9) Manual proof approval (default behavior)
PROOF_ARTIFACT_ID=$(curl -s "$BASE_URL/ucp/orders/$ORDER_ID" \
  -H "Request-Id: $(REQ_ID)" \
  -H "UCP-Agent: $UCP_AGENT" | jq -r '.line_items[] | select(.id=="li_flyer") | .print.content_checks.proof_artifact_id')

curl -s -X POST "$BASE_URL/ucp/orders/$ORDER_ID/print/line-items/li_flyer/proof-approvals" \
  -H "Request-Id: $(REQ_ID)" \
  -H "UCP-Agent: $UCP_AGENT" \
  -H "Idempotency-Key: $(IDEMP)" \
  -H "Content-Type: application/json" \
  -d "{\"approval_status\":\"approved\",\"proof_artifact_id\":\"$PROOF_ARTIFACT_ID\",\"content_version\":\"v1\"}"

# 10) Request order cancellation
curl -s -X POST "$BASE_URL/ucp/orders/$ORDER_ID/print/cancellation" \
  -H "Request-Id: $(REQ_ID)" \
  -H "UCP-Agent: $UCP_AGENT" \
  -H "Idempotency-Key: $(IDEMP)" \
  -H "Content-Type: application/json" \
  -d '{"reason":"buyer changed plans"}'

# Optional: read updated cancellation state
sleep 4
curl -s "$BASE_URL/ucp/orders/$ORDER_ID" \
  -H "Request-Id: $(REQ_ID)" \
  -H "UCP-Agent: $UCP_AGENT" | jq '.print.cancellation'
```

## MCP walkthrough

Tools exposed by `POST /ucp/mcp`:

- `create_checkout`
- `get_checkout`
- `update_checkout`
- `complete_checkout`
- `cancel_checkout`
- `get_order`
- `create_quote_request`
- `get_quote_request`
- `submit_line_content`
- `approve_line_proof`
- `request_order_cancellation`

For all tools, include `arguments.meta.ucp-agent.profile`.
For mutating tools, include `arguments.meta.idempotency-key` (UUID).

```bash
BASE_URL="http://localhost:8080"

# initialize
curl -s -X POST "$BASE_URL/ucp/mcp" \
  -H 'Content-Type: application/json' \
  -d '{
    "jsonrpc":"2.0",
    "id":"init-1",
    "method":"initialize",
    "params":{
      "protocolVersion":"2025-06-18",
      "capabilities":{"tools":{}},
      "clientInfo":{"name":"demo-client","version":"1.0"}
    }
  }'

# tools/list
curl -s -X POST "$BASE_URL/ucp/mcp" \
  -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":"list-1","method":"tools/list","params":{}}'

# tools/call example: create_checkout
curl -s -X POST "$BASE_URL/ucp/mcp" \
  -H 'Content-Type: application/json' \
  -d '{
    "jsonrpc":"2.0",
    "id":"call-1",
    "method":"tools/call",
    "params":{
      "name":"create_checkout",
      "arguments":{
        "meta":{
          "ucp-agent":{"profile":"https://platform.example/.well-known/ucp"},
          "idempotency-key":"11111111-1111-1111-1111-111111111111"
        },
        "checkout":{
          "line_items":[{
            "id":"li_cards",
            "item":{"id":"business_cards"},
            "quantity":1,
            "print":{
              "specification":{
                "format":"compact",
                "compact":{
                  "copies":100,
                  "dimensions_mm":{"width":89,"height":51},
                  "pages":2,
                  "media":"cardstock_16pt",
                  "color":{"mode":"cmyk"}
                }
              }
            }
          }]
        }
      }
    }
  }'
```

## Docker

The image keeps server files at `/app` with `WORKDIR /app`, so the default `CATALOG_CSV=data/products.csv` resolves to `/app/data/products.csv`.

```bash
docker build -t ucpprint-demo ./server
docker run --rm -p 8080:8080 -e PORT=8080 ucpprint-demo
```

## GitHub Actions + Cloud Run

Workflow: `.github/workflows/print-server.yml`

- Triggers on push/PR to `preliminary/prototype/1` for `server/**`, `source/**`, and workflow changes.
- `test` job: install `requirements-dev.txt`, run `ruff`, run `pytest --cov=app --cov-report=term-missing`.
- `schema-validation` job: run `scripts/test_print_extension_qm.py` and `ucp-schema lint source/` to verify schema conformance.
- `build` job: build once, smoke-test `/healthz` and `/.well-known/ucp`, export tested image as artifact.
- `deploy` job (push only, when `vars.CLOUD_RUN_DEPLOY == 'true'`): load tested image, push to Artifact Registry, deploy Cloud Run (`europe-west1`, `ucpprint-cip4-org`, `--allow-unauthenticated`, `--port 8080`, `--min-instances 0`, `--max-instances 1`, `PUBLIC_BASE_URL=https://ucpprint.cip4.org`).

Required GitHub config:

- Variable: `CLOUD_RUN_DEPLOY` = `true`
- Variable: `GCP_PROJECT_ID`
- Secret: `GCP_WORKLOAD_IDENTITY_PROVIDER`
- Secret: `GCP_SERVICE_ACCOUNT`

## One-time GCP setup

Create Artifact Registry repo:

```bash
gcloud artifacts repositories create docker-images \
  --repository-format=docker \
  --location=europe-west1 \
  --description="Docker images for UCP print demo"
```

Configure Workload Identity Federation and permissions for the deployer service account:

- `roles/run.admin`
- `roles/artifactregistry.writer`
- `roles/iam.serviceAccountUser`
- external principal: `roles/iam.workloadIdentityUser`

Map custom domain:

```bash
gcloud beta run domain-mappings create \
  --service ucpprint-cip4-org \
  --domain ucpprint.cip4.org \
  --region europe-west1
```

Then create DNS:

- `CNAME ucpprint.cip4.org -> ghs.googlehosted.com.`

## Demo caveats

- Public demo with no auth.
- Artwork upload is spoofed for workflow simulation.
- Manual proof approval is required by default (`AUTO_APPROVE_PROOFS=false`).
- Scale-to-zero/restart resets in-memory state.