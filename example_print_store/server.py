import json
import uuid
from copy import deepcopy
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse


HOST = "127.0.0.1"
PORT = 8765
BASE_DIR = Path(__file__).resolve().parent
DATA_FILE = BASE_DIR / "data" / "products.json"
PROFILE_FILE = BASE_DIR / "ucp-profile.json"

STATIC_FILES = {
    "/": "index.html",
    "/index.html": "index.html",
    "/print-extension": "print-extension.html",
    "/print-extension.html": "print-extension.html",
    "/styles.css": "styles.css",
    "/app.js": "app.js",
    "/data/products.json": "data/products.json",
    "/schemas/print/print.json": "schemas/print/print.json",
}

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
}

STATE = {
    "last_cart": None,
    "last_checkout": None,
    "last_order": None,
}


def load_json(path: Path):
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


CATALOG_DATA = load_json(DATA_FILE)
PROFILE_DATA = load_json(PROFILE_FILE)


def utc_now_iso():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds")


def build_indexes():
    item_index = {}
    product_index = {}
    for product in CATALOG_DATA["products"]:
        product_index[product["id"]] = product
        for variant in product.get("variants", []):
            for item in variant.get("items", []):
                item_index[item["id"]] = {
                    "product": product,
                    "variant": variant,
                    "item": item,
                }
                item_index[f"{variant['id']}:{item['id']}"] = {
                    "product": product,
                    "variant": variant,
                    "item": item,
                }
            item_index.setdefault(variant["id"], {
                "product": product,
                "variant": variant,
                "item": variant["items"][0],
            })
            item_index.setdefault(variant["sku"], {
                "product": product,
                "variant": variant,
                "item": variant["items"][0],
            })
    return product_index, item_index


PRODUCT_INDEX, ITEM_INDEX = build_indexes()


def base_ucp(capability: str):
    return {"ucp": {"capability": capability, "version": "1.0"}}


def parse_body(handler: BaseHTTPRequestHandler):
    content_length = int(handler.headers.get("Content-Length", "0"))
    if content_length <= 0:
        return {}
    raw = handler.rfile.read(content_length).decode("utf-8")
    if not raw:
        return {}
    return json.loads(raw)


def send_json(handler: BaseHTTPRequestHandler, payload, status=200):
    body = json.dumps(payload, indent=2).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def send_text(handler: BaseHTTPRequestHandler, text: str, status=400):
    body = text.encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "text/plain; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def normalize_query(query):
    return (query or "").strip().lower()


def catalog_products_for_response(products):
    return deepcopy(products)


def filter_products(query):
    if not query:
        return CATALOG_DATA["products"]
    q = normalize_query(query)
    result = []
    for product in CATALOG_DATA["products"]:
        in_product = q in product["name"].lower() or q in product.get("description", "").lower()
        in_variant = any(
            q in variant.get("name", "").lower()
            or q in str(variant.get("supplier_print_description", {}).get("print_product", {}).get("paper", "")).lower()
            or (q in ("embossed", "embossing") and variant.get("supplier_print_description", {}).get("print_product", {}).get("embossing") is True)
            for variant in product.get("variants", [])
        )
        if in_product or in_variant:
            result.append(product)
    return result


def validate_buyer_print(line_item, position):
    item = line_item.get("item", {})
    has_supplier_desc = "supplier_print_description" in item
    has_buyer_desc = "buyer_print_description" in item
    if has_supplier_desc and not has_buyer_desc:
        return f"line_items[{position}].item.supplier_print_description is not allowed in buyer requests"
    buyer_desc = item.get("buyer_print_description")
    if not isinstance(buyer_desc, dict):
        return f"line_items[{position}].item.buyer_print_description is required"
    if has_supplier_desc:
        return f"line_items[{position}].item cannot include both buyer and supplier print descriptions"
    if not buyer_desc.get("schema"):
        return f"line_items[{position}].item.buyer_print_description.schema is required"
    if not isinstance(buyer_desc.get("print_product"), dict):
        return f"line_items[{position}].item.buyer_print_description.print_product must be an object"
    print_product = buyer_desc["print_product"]
    required_fields = ("selected_variant_id", "paper", "embossing", "production_option_id")
    missing = [field for field in required_fields if field not in print_product]
    if missing:
        return f"line_items[{position}].item.buyer_print_description.print_product missing: {', '.join(missing)}"
    if print_product["production_option_id"] not in {
        "opt-production-1-day",
        "opt-production-3-day",
        "opt-production-7-day",
    }:
        return f"line_items[{position}].item.buyer_print_description.print_product.production_option_id is unknown"
    uploads = buyer_desc.get("print_upload")
    if not isinstance(uploads, list) or not uploads:
        return f"line_items[{position}].item.buyer_print_description.print_upload must be a non-empty array"
    for upload in uploads:
        if not isinstance(upload, dict):
            return f"line_items[{position}].item.buyer_print_description.print_upload entries must be objects"
        upload_url = upload.get("url")
        if not isinstance(upload_url, str) or not upload_url.strip():
            return f"line_items[{position}].item.buyer_print_description.print_upload entries must include url"
    return None


def validate_line_items(payload):
    line_items = payload.get("line_items")
    if not isinstance(line_items, list) or not line_items:
        return False, "line_items must be a non-empty array"

    for index, line in enumerate(line_items):
        quantity = line.get("quantity")
        if not isinstance(quantity, int) or quantity <= 0:
            return False, f"line_items[{index}].quantity must be a positive integer"

        item = line.get("item", {})
        item_id = item.get("id")
        if item_id not in ITEM_INDEX:
            return False, f"line_items[{index}].item.id '{item_id}' is unknown"

        validation_error = validate_buyer_print(line, index)
        if validation_error:
            return False, validation_error

        entry = ITEM_INDEX[item_id]
        print_product = item["buyer_print_description"]["print_product"]
        selected_variant_id = print_product["selected_variant_id"]
        if selected_variant_id != entry["variant"]["id"]:
            return False, f"line_items[{index}].item selected_variant_id does not match item.id"
        variant_print = entry["variant"]["supplier_print_description"]["print_product"]
        if print_product["paper"] != variant_print["paper"]:
            return False, f"line_items[{index}].item paper does not match selected variant"
        if print_product["embossing"] != variant_print["embossing"]:
            return False, f"line_items[{index}].item embossing does not match selected variant"

        if entry["product"]["id"] == "prod-business-cards" and quantity % 50 != 0:
            return False, f"line_items[{index}].quantity must be a multiple of 50 for business cards"

    return True, None


def make_presigned_uploads(line_id, uploads):
    result = []
    for upload in uploads:
        product_part = upload.get("product_part", "artwork")
        expires_at = upload.get("expires_at")
        if not isinstance(expires_at, str) or not expires_at.strip():
            expires_at = "2026-12-31T23:59:59Z"
        result.append(
            {
                "url": f"http://{HOST}:{PORT}/upload-targets/{line_id}/{product_part}/{uuid.uuid4().hex}",
                "expires_at": expires_at,
                "product_part": product_part,
                "first_page": upload.get("first_page", 0),
                "last_page": upload.get("last_page", 0),
            }
        )
    return result


def price_for_line(item_id, quantity):
    entry = ITEM_INDEX[item_id]
    variant = entry["variant"]
    if entry["product"]["id"] == "prod-business-cards":
        unit_prices = variant.get("unit_prices", [])
        for tier in sorted(unit_prices, key=lambda value: value["package_quantity"], reverse=True):
            if quantity >= tier["package_quantity"]:
                if tier["package_quantity"] == 50:
                    return tier["total_amount_minor_units"] / 100.0
                return tier["total_amount_minor_units"] / 100.0
        return variant.get("unit_price", 0.0)
    return variant.get("unit_price", 0.0) * quantity


def round_money(value):
    return round(value + 1e-8, 2)


def production_fulfillment(entry, selected_option_id="opt-production-7-day"):
    options = entry["variant"].get("fulfillment", {}).get("methods", [{}])[0].get("options", [])
    if not options:
        options = [
            {"id": "opt-production-1-day", "title": "1 Day Express Production", "description": "Fast-track production.", "totals": [{"type": "fee", "amount": 3000 if entry["product"]["id"] == "prod-business-cards" else 3500, "currency": "USD"}]},
            {"id": "opt-production-3-day", "title": "3 Day Standard Production", "description": "Standard production.", "totals": [{"type": "fee", "amount": 1500, "currency": "USD"}]},
            {"id": "opt-production-7-day", "title": "7 Day Economy Production", "description": "Economy production.", "totals": [{"type": "fee", "amount": 0, "currency": "USD"}]},
        ]
    return {
        "status": "pending",
        "methods": [{
            "type": "production",
            "options": deepcopy(options),
        }],
    }


def production_fee(entry, option_id):
    methods = entry["variant"].get("fulfillment", {}).get("methods", [])
    if not methods:
        return 0.0
    for option in methods[0].get("options", []):
        if option["id"] == option_id:
            return sum(t.get("amount", 0) for t in option.get("totals", []) if t.get("type") == "fee") / 100.0
    return 0.0


def build_supplier_item(line):
    item_id = line["item"]["id"]
    entry = ITEM_INDEX[item_id]
    original_uploads = line["item"]["buyer_print_description"]["print_upload"]
    supplier_uploads = make_presigned_uploads(line["id"], original_uploads)
    buyer_data = line["item"]["buyer_print_description"]["print_product"]
    supplier_data = deepcopy(entry["variant"]["supplier_print_description"]["print_product"])
    supplier_data.update(deepcopy(buyer_data))
    supplier_data.update({
        "selected_variant_id": entry["variant"]["id"],
        "production_option_id": buyer_data["production_option_id"],
        "validated_at": utc_now_iso(),
    })

    supplier_item = {
        "id": entry["item"]["id"],
        "name": entry["item"]["name"],
        "supplier_print_description": {
            "schema": entry["item"]["supplier_print_description"]["schema"],
            "print_upload": supplier_uploads,
            "print_product": supplier_data,
        },
    }

    if entry["product"]["id"] == "prod-business-cards":
        supplier_item["quantity_unit"] = deepcopy(entry["variant"].get("quantity_unit"))
        supplier_item["unit_prices"] = deepcopy(entry["variant"].get("unit_prices", []))

    return supplier_item


def build_priced_line_items(line_items):
    priced = []
    subtotal = 0.0
    fee_total = 0.0
    for raw_line in line_items:
        line = deepcopy(raw_line)
        line_id = line.get("id") or f"line-{uuid.uuid4().hex[:8]}"
        line["id"] = line_id
        item_id = line["item"]["id"]
        entry = ITEM_INDEX[item_id]
        buyer_product = line["item"]["buyer_print_description"]["print_product"]
        option_id = buyer_product["production_option_id"]
        unit_price = price_for_line(item_id, line["quantity"])
        fee = production_fee(entry, option_id)
        subtotal += unit_price
        fee_total += fee
        priced.append(
            {
                "id": line_id,
                "quantity": line["quantity"],
                "item": build_supplier_item(line),
                "unit_price": round_money(unit_price),
                "fulfillment": production_fulfillment(entry, option_id),
                "selected_production_option_id": option_id,
            }
        )
    tax = round_money(subtotal * 0.0)
    total = round_money(subtotal + fee_total + tax)
    return priced, round_money(subtotal), round_money(fee_total), tax, total


def build_cart_response(payload):
    priced_line_items, subtotal, fee, tax, total = build_priced_line_items(payload["line_items"])
    groups = []
    for line in priced_line_items:
        option_id = line["selected_production_option_id"]
        entry = ITEM_INDEX[line["item"]["id"]]
        groups.append({
            "id": f"group-{line['id']}-production",
            "line_item_ids": [line["id"]],
            "options": line["fulfillment"]["methods"][0]["options"],
            "selected_option_id": option_id,
        })
    cart = {
        **base_ucp("dev.ucp.shopping.cart"),
        "id": f"cart-{uuid.uuid4().hex[:8]}",
        "line_items": priced_line_items,
        "currency": payload.get("currency", CATALOG_DATA.get("currency", "USD")),
        "totals": {"subtotal": subtotal, "fee": fee, "tax": tax, "total": total},
        "fulfillment": {"status": "pending", "methods": [{"type": "production", "groups": groups}]},
    }
    return cart


def build_checkout_response(payload):
    priced_line_items, subtotal, fee, tax, total = build_priced_line_items(payload["line_items"])
    groups = []
    for line in priced_line_items:
        option_id = line["selected_production_option_id"]
        groups.append({
            "id": f"group-{line['id']}-production",
            "line_item_ids": [line["id"]],
            "options": line["fulfillment"]["methods"][0]["options"],
            "selected_option_id": option_id,
        })
    checkout_id = f"checkout-{uuid.uuid4().hex[:8]}"
    checkout = {
        **base_ucp("dev.ucp.shopping.checkout"),
        "id": checkout_id,
        "status": "ready_for_complete",
        "line_items": priced_line_items,
        "currency": payload.get("currency", CATALOG_DATA.get("currency", "USD")),
        "totals": [
            {"type": "subtotal", "amount": {"signed": int(round(subtotal * 100))}},
            {"type": "fee", "amount": {"signed": int(round(fee * 100))}},
            {"type": "tax", "amount": {"signed": int(round(tax * 100))}},
            {"type": "total", "amount": {"signed": int(round(total * 100))}},
        ],
        "fulfillment": {"status": "pending", "methods": [{"type": "production", "groups": groups}]},
        "links": {
            "payment_url": f"http://{HOST}:{PORT}/demo-pay/{checkout_id}",
            "self": f"http://{HOST}:{PORT}/api/checkout/{checkout_id}",
        },
    }
    return checkout


def build_order_from_checkout(checkout_payload):
    order_id = f"order-{uuid.uuid4().hex[:8]}"
    totals_by_type = {
        entry["type"]: entry["amount"]["signed"] / 100.0
        for entry in checkout_payload["totals"]
    }
    groups = []
    for line in checkout_payload["line_items"]:
        supplier_item = line["item"]
        option_id = supplier_item["supplier_print_description"]["print_product"].get("production_option_id", "opt-production-7-day")
        groups.append({
            "id": f"group-{line['id']}-production",
            "line_item_ids": [line["id"]],
            "options": line["fulfillment"]["methods"][0]["options"],
            "selected_option_id": option_id,
        })
    order = {
        **base_ucp("dev.ucp.shopping.order"),
        "id": order_id,
        "checkout_id": checkout_payload["id"],
        "permalink_url": f"http://{HOST}:{PORT}/orders/{order_id}",
        "line_items": [
            {
                "id": line["id"],
                "status": "processing",
                "quantity": {
                    "original": line["quantity"],
                    "total": line["quantity"],
                    "fulfilled": 0,
                },
                "item": {
                    "id": line["item"]["id"],
                    "title": line["item"]["name"],
                    "supplier_print_description": line["item"]["supplier_print_description"],
                },
                "fulfillment": line["fulfillment"],
            }
            for line in checkout_payload["line_items"]
        ],
        "currency": checkout_payload.get("currency", "USD"),
        "totals": {
            "subtotal": totals_by_type.get("subtotal", 0.0),
            "fee": totals_by_type.get("fee", 0.0),
            "tax": totals_by_type.get("tax", 0.0),
            "total": totals_by_type.get("total", 0.0),
        },
        "fulfillment": {"status": "pending", "methods": [{"type": "production", "groups": groups}]},
        "messages": [
            {
                "type": "info",
                "code": "order_created",
                "path": "$",
                "content": "Order created from checkout completion.",
            }
        ],
    }
    return order


def build_direct_reject_demo():
    line = {
        "id": "line-1",
        "status": "removed",
        "quantity": {"original": 1, "total": 0, "fulfilled": 0},
        "item": {"id": "item-booklet-a4-130gsm", "title": "A4 Booklet 130gsm Gloss"},
    }
    return {
        **base_ucp("dev.ucp.shopping.order"),
        "id": f"order-{uuid.uuid4().hex[:8]}",
        "checkout_id": STATE["last_checkout"]["id"] if STATE["last_checkout"] else "checkout-demo",
        "permalink_url": f"http://{HOST}:{PORT}/orders/reject-demo",
        "line_items": [line],
        "currency": "USD",
        "totals": {"subtotal": 0.0, "tax": 0.0, "total": 0.0},
        "fulfillment": {"status": "cancelled"},
        "messages": [
            {
                "type": "warning",
                "code": "preflight_issue_missing_bleed",
                "path": "$.line_items[0]",
                "content": "Artwork is missing bleed requirements.",
            },
            {
                "type": "warning",
                "code": "preflight_issue_low_resolution",
                "path": "$.line_items[0]",
                "content": "Artwork resolution is below recommended minimum.",
            },
            {
                "type": "error",
                "code": "preflight_failed",
                "path": "$.line_items[0]",
                "content": "Preflight failed before acceptance; line item was removed and order was cancelled.",
                "severity": "unrecoverable",
            }
        ],
    }


def build_belated_cancel_demo():
    now = utc_now_iso()
    line = {
        "id": "line-1",
        "status": "removed",
        "quantity": {"original": 1, "total": 0, "fulfilled": 0},
        "item": {"id": "item-booklet-a4-130gsm", "title": "A4 Booklet 130gsm Gloss"},
    }
    return {
        **base_ucp("dev.ucp.shopping.order"),
        "id": f"order-{uuid.uuid4().hex[:8]}",
        "checkout_id": STATE["last_checkout"]["id"] if STATE["last_checkout"] else "checkout-demo",
        "permalink_url": f"http://{HOST}:{PORT}/orders/belated-cancel-demo",
        "line_items": [line],
        "currency": "USD",
        "totals": {"subtotal": 0.0, "tax": 0.0, "total": 0.0},
        "fulfillment": {"status": "cancelled"},
        "adjustments": [
            {
                "id": "adj-1",
                "type": "cancellation",
                "status": "completed",
                "occurred_at": now,
                "line_items": [{"id": "line-1", "quantity": -1}],
                "totals": [],
                "description": "preflight_failed_after_acceptance",
            }
        ],
        "messages": [
            {
                "type": "warning",
                "code": "belated_supplier_cancellation",
                "path": "$.line_items[0]",
                "content": "Supplier cancelled after initial acceptance.",
            },
            {
                "type": "error",
                "code": "preflight_failed_after_acceptance",
                "path": "$.line_items[0]",
                "content": "Post-acceptance preflight failed; cancellation was completed and the line item was removed.",
                "severity": "unrecoverable",
            }
        ],
    }


class PrintStoreHandler(BaseHTTPRequestHandler):
    server_version = "ExamplePrintStore/1.0"

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/.well-known/ucp":
            return send_json(self, PROFILE_DATA)

        if parsed.path == "/api/catalog/search":
            query = parse_qs(parsed.query).get("query", [""])[0]
            products = catalog_products_for_response(filter_products(query))
            payload = {**base_ucp("dev.ucp.shopping.catalog.search"), "products": products}
            return send_json(self, payload)

        if parsed.path in STATIC_FILES:
            return self.serve_static(STATIC_FILES[parsed.path])

        if parsed.path.startswith("/schemas/print/types/"):
            types_dir = (BASE_DIR / "schemas" / "print" / "types").resolve()
            requested_path = (BASE_DIR / parsed.path.lstrip("/")).resolve()
            try:
                relative_to_types = requested_path.relative_to(types_dir)
            except ValueError:
                relative_to_types = None

            if relative_to_types and requested_path.is_file() and requested_path.suffix.lower() == ".json":
                return self.serve_static((Path("schemas") / "print" / "types" / relative_to_types).as_posix())

        return send_text(self, "Not Found", status=404)

    def do_POST(self):
        parsed = urlparse(self.path)
        try:
            payload = parse_body(self)
        except json.JSONDecodeError:
            return send_json(self, {"error": "Invalid JSON payload"}, status=400)

        if parsed.path == "/api/catalog/lookup":
            ids = payload.get("ids") or payload.get("product_ids") or []
            if not isinstance(ids, list):
                return send_json(self, {"error": "ids must be an array"}, status=400)
            products = [PRODUCT_INDEX[p] for p in ids if p in PRODUCT_INDEX]
            response = {**base_ucp("dev.ucp.shopping.catalog.lookup"), "products": catalog_products_for_response(products)}
            return send_json(self, response)

        if parsed.path == "/api/cart":
            ok, error = validate_line_items(payload)
            if not ok:
                return send_json(self, {"error": error}, status=400)
            cart = build_cart_response(payload)
            STATE["last_cart"] = cart
            return send_json(self, cart)

        if parsed.path == "/api/checkout":
            ok, error = validate_line_items(payload)
            if not ok:
                return send_json(self, {"error": error}, status=400)
            checkout = build_checkout_response(payload)
            STATE["last_checkout"] = checkout
            return send_json(self, checkout)

        if parsed.path == "/api/checkout/complete":
            checkout_payload = payload if payload.get("id") else STATE.get("last_checkout")
            if not checkout_payload:
                return send_json(self, {"error": "No checkout available to complete"}, status=400)
            order = build_order_from_checkout(checkout_payload)
            STATE["last_order"] = order
            return send_json(self, order)

        if parsed.path == "/api/order/reject-demo":
            order = build_direct_reject_demo()
            STATE["last_order"] = order
            return send_json(self, order)

        if parsed.path == "/api/order/belated-cancel-demo":
            order = build_belated_cancel_demo()
            STATE["last_order"] = order
            return send_json(self, order)

        return send_text(self, "Not Found", status=404)

    def serve_static(self, relative_path: str):
        file_path = BASE_DIR / relative_path
        if not file_path.exists() or not file_path.is_file():
            return send_text(self, "Not Found", status=404)
        content = file_path.read_bytes()
        mime_type = MIME_TYPES.get(file_path.suffix.lower(), "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", mime_type)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, fmt, *args):
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        message = fmt % args
        print(f"[{timestamp}] {self.client_address[0]} {message}")


def main():
    server = ThreadingHTTPServer((HOST, PORT), PrintStoreHandler)
    print(f"Example print store running on http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
