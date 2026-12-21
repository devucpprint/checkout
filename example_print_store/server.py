import json
import uuid
import sqlite3
import threading
from copy import deepcopy
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

from data.catalog_helper import build_mixed_catalog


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

MERCHANT_INDEX = {}
MERCHANT_LOCK = threading.Lock()
MERCHANT_BOOTSTRAPPED = False
MERCHANT_LAST_REINDEX = None
MERCHANT_DB = BASE_DIR / "dispatcher.db"

XJDF_SCHEMA = "https://schemas.cip4.org/xjdf/2.2/xjdf.json"
PTPGE_SCHEMA = "https://ptpge.org/v1/schemas/product-description/1.schema.json"
REUSE_SCHEMA = "https://example.local/schemas/print/item-spec/1.0"
NOVEL_SCHEMA = "https://example.local/schemas/print/proprietary-novel/1.0"
STICKER_PROPRIETARY_SCHEMA = "https://example.local/schemas/print/sticker/1.0"

STORE_PROFILES = {
    "xjdf-booklets": ("XJDF Booklets", "XJDF", XJDF_SCHEMA),
    "xjdf-cards": ("XJDF Cards", "XJDF", XJDF_SCHEMA),
    "xjdf-flyers": ("XJDF Flyers", "XJDF", XJDF_SCHEMA),
    "xjdf-mixed": ("XJDF Mixed Print", "XJDF", XJDF_SCHEMA),
    "ptpge-booklets": ("PTPGE Booklets", "PTPGE", PTPGE_SCHEMA),
    "ptpge-cards": ("PTPGE Cards", "PTPGE", PTPGE_SCHEMA),
    "ptpge-flyers": ("PTPGE Flyers", "PTPGE", PTPGE_SCHEMA),
    "ptpge-mixed": ("PTPGE Mixed Print", "PTPGE", PTPGE_SCHEMA),
    "proprietary-reuse": ("Proprietary Reuse", "Proprietary", REUSE_SCHEMA),
    "proprietary-novel": ("Proprietary Novel", "Proprietary Novel", NOVEL_SCHEMA),
    "stickers-xjdf": ("XJDF Stickers", "XJDF", XJDF_SCHEMA),
    "stickers-ptpge": ("PTPGE Stickers", "PTPGE", PTPGE_SCHEMA),
    "stickers-proprietary": ("Proprietary Stickers", "Proprietary", STICKER_PROPRIETARY_SCHEMA),
}

STORE_CONFIG = {}
for _store_name, _store_profile in STORE_PROFILES.items():
    _display_name, _intent_format, _print_schema = _store_profile
    STORE_CONFIG[_store_name] = {
        "name": _display_name,
        "intent_format": _intent_format,
        "print_schema": _print_schema,
        "discovery_endpoint": f"http://127.0.0.1:{PORT}/{_store_name}/.well-known/ucp",
        "catalog_endpoint": f"http://127.0.0.1:{PORT}/api/{_store_name}/catalog/search",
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


def store_product_catalog(store):
    name, intent_format, schema = STORE_PROFILES[store]
    if store in {"xjdf-mixed", "ptpge-mixed"}:
        return build_mixed_catalog(store, intent_format, schema)
    kind = store.split("-", 1)[1] if "-" in store else "mixed"
    if store == "stickers-xjdf":
        kinds = [
            ("Circle Spot-Color Vinyl Sticker", {"shape": "circle", "color_effect": "spot-color", "material": "vinyl"}, "permanent", 25),
            ("Square Metallic Transparent Sticker", {"shape": "square", "color_effect": "metallic", "material": "transparent"}, "permanent", 50),
            ("Die-Cut Fluorescent Removable Sticker", {"shape": "die-cut", "color_effect": "fluorescent", "material": "removable paper"}, "removable", 25),
        ]
    elif store == "stickers-ptpge":
        kinds = [
            ("Rounded-Rectangle Matte Polypropylene Sticker", {"shape": "rounded-rectangle", "color_effect": "matte", "material": "polypropylene"}, "permanent", 25),
            ("Oval Gloss Clear-PET Sticker", {"shape": "oval", "color_effect": "gloss", "material": "clear PET"}, "permanent", 50),
            ("Die-Cut Holographic Recycled-Paper Sticker", {"shape": "die-cut", "color_effect": "holographic", "material": "recycled paper"}, "removable", 25),
        ]
    elif store == "stickers-proprietary":
        kinds = [
            ("Heart Foil Vinyl Sticker", {"shape": "heart", "color_effect": "foil", "material": "vinyl"}, "permanent", 25),
            ("Arch Glow-in-the-Dark Fabric Sticker", {"shape": "arch", "color_effect": "glow-in-the-dark", "material": "fabric"}, "removable", 50),
            ("Star Color-Changing Kraft Sticker", {"shape": "star", "color_effect": "color-changing", "material": "kraft"}, "permanent", 25),
        ]
    elif store == "proprietary-reuse":
        kinds = [
            ("Reusable Card Specification", {"front_back": True, "safe_margin_mm": 4}),
            ("Reusable Flyer Specification", {"front_back": False, "safe_margin_mm": 3}),
        ]
    elif store == "proprietary-novel":
        kinds = [
            ("Novel Premium Card", {"stock": "Silk 350gsm", "embossing": True, "bleed_mm": 3, "color_mode": "CMYK", "quantity": 250}),
            ("Novel Embossed Booklet", {"stock": "Uncoated 200gsm", "embossing": True, "bleed_mm": 3, "color_mode": "CMYK", "quantity": 100}),
        ]
    else:
        if kind == "cards":
            kinds = [
                ("Standard Business Cards", {"product_type": "cards", "size": "85x55mm", "stock": "350gsm silk"}),
                ("Embossed Business Cards", {"product_type": "cards", "size": "85x55mm", "stock": "350gsm silk", "embossing": True}),
            ]
        elif kind == "booklets":
            kinds = [
                ("Saddle-Stitch Booklet", {"product_type": "booklet", "binding": "saddle_stitch", "pages": 24}),
                ("Perfect-Bound Booklet", {"product_type": "booklet", "binding": "perfect_bound", "pages": 48}),
            ]
        elif kind == "flyers":
            kinds = [
                ("A5 Flyers", {"product_type": "flyer", "size": "A5", "stock": "170gsm gloss"}),
                ("A6 Flyers", {"product_type": "flyer", "size": "A6", "stock": "150gsm silk"}),
            ]
        else:
            kinds = [
                ("Mixed Cards", {"product_type": "cards", "size": "85x55mm"}),
                ("Mixed Flyers", {"product_type": "flyer", "size": "A5"}),
                ("Mixed Booklets", {"product_type": "booklet", "binding": "saddle_stitch", "pages": 24}),
            ]

    products = []
    is_sticker_store = store in {"stickers-xjdf", "stickers-ptpge", "stickers-proprietary"}
    for index, kind_entry in enumerate(kinds, start=1):
        if is_sticker_store:
            title, print_product, adhesive, increment = kind_entry
            if store == "stickers-proprietary":
                print_product = {
                    **deepcopy(print_product),
                    "adhesive": adhesive,
                    "quantity": increment,
                    "unit": "stickers",
                }
            else:
                print_product = deepcopy(print_product)
            product_id = f"{store}-sticker-{index}"
            variant_id = f"{store}-variant-{index}"
            item_id = f"{store}-item-{print_product['shape']}"
            description = {"schema": schema, "print_product": deepcopy(print_product)}
            products.append({
                "id": product_id,
                "name": title,
                "description": f"Self-adhesive sticker: {print_product['shape']}, {print_product['color_effect']}, {print_product['material']}.",
                "intent_format": intent_format,
                "print_description": deepcopy(description),
                "variants": [{
                    "id": variant_id,
                    "sku": f"{store.upper()}-{index:03d}",
                    "name": f"{title} variant",
                    "unit_price": 10.0 + index * 5,
                    "quantity_unit": {
                        "unit": "C62",
                        "scale": 0,
                        "display_text": "stickers",
                        "increment": increment,
                    },
                    "print_description": deepcopy(description),
                    "items": [{
                        "id": item_id,
                        "name": title,
                        "print_description": deepcopy(description),
                    }],
                }],
            })
        else:
            title, print_product = kind_entry
            product_id = f"{store}-prod-{index}"
            description = {"schema": schema, "print_product": deepcopy(print_product)}
            products.append({
                "id": product_id,
                "name": title,
                "description": f"{name} {intent_format} print product.",
                "intent_format": intent_format,
                "print_description": deepcopy(description),
                "variants": [{
                    "id": f"{product_id}-default",
                    "sku": f"{store.upper()}-{index:03d}",
                    "name": f"{title} Default",
                    "unit_price": 10.0 + index * 5,
                    "print_description": deepcopy(description),
                }],
            })
    return products


def store_profile(store):
    name, intent_format, schema = STORE_PROFILES[store]
    base_url = f"http://127.0.0.1:{PORT}"
    profile = deepcopy(PROFILE_DATA)
    profile["ucp"]["services"]["dev.ucp.shopping"][0]["endpoint"] = f"{base_url}/api/{store}"
    profile["ucp"]["capabilities"]["org.ucpprint.print"][0]["spec"] = f"{base_url}/{store}"
    profile["ucp"]["capabilities"]["org.ucpprint.print"][0]["schema"] = f"{base_url}/schemas/print/print.json"
    profile["ucp"]["capabilities"]["org.ucpprint.print"][0]["store"] = {
        "name": name,
        "intent_format": intent_format,
        "print_description_schema": schema,
        "catalog": f"{base_url}/api/{store}/catalog/search",
        "catalog_endpoint": STORE_CONFIG[store]["catalog_endpoint"],
        "discovery_endpoint": STORE_CONFIG[store]["discovery_endpoint"],
    }
    return profile


def _local_http_json(url, method="GET", payload=None, timeout=5):
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = Request(url, data=data, headers=headers, method=method)
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def _flatten_index_text(value):
    if isinstance(value, dict):
        return " ".join(_flatten_index_text(v) for v in value.values())
    if isinstance(value, list):
        return " ".join(_flatten_index_text(v) for v in value)
    return str(value or "")


def persist_merchant_index():
    try:
        with sqlite3.connect(MERCHANT_DB) as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS merchant_entries (
                    store TEXT PRIMARY KEY,
                    profile_json TEXT NOT NULL,
                    products_json TEXT NOT NOT NULL,
                    reindexed_at TEXT NOT NULL
                )
            """.replace("TEXT NOT NOT NULL", "TEXT NOT NULL"))
            connection.executemany(
                "INSERT OR REPLACE INTO merchant_entries(store, profile_json, products_json, reindexed_at) "
                "VALUES (?, ?, ?, ?)",
                [
                    (
                        store,
                        json.dumps(entry["profile"]),
                        json.dumps(entry["products"]),
                        entry["reindexed_at"],
                    )
                    for store, entry in MERCHANT_INDEX.items()
                ],
            )
    except sqlite3.Error as error:
        print(f"Dispatcher SQLite persistence unavailable: {error}")


def bootstrap_merchant_index(force=False):
    global MERCHANT_BOOTSTRAPPED, MERCHANT_LAST_REINDEX
    if MERCHANT_BOOTSTRAPPED and not force:
        return
    with MERCHANT_LOCK:
        if MERCHANT_BOOTSTRAPPED and not force:
            return
        reindexed_at = utc_now_iso()
        for store, config in STORE_CONFIG.items():
            try:
                profile = _local_http_json(config["discovery_endpoint"])
                catalog_url = f"{config['catalog_endpoint']}?query="
                catalog = _local_http_json(catalog_url)
                products = catalog.get("products", []) if isinstance(catalog, dict) else []
                normalized_products = []
                for product in products:
                    variants = product.get("variants") or []
                    normalized = deepcopy(product)
                    normalized["intent_format"] = product.get(
                        "intent_format",
                        profile.get("ucp", {}).get("capabilities", {}).get(
                            "org.ucpprint.print", [{}]
                        )[0].get("store", {}).get("intent_format", config["intent_format"]),
                    )
                    normalized["print_description"] = product.get("print_description") or {}
                    normalized["_index_text"] = _flatten_index_text(normalized)
                    normalized["_store"] = store
                    for variant in variants:
                        variant["_index_text"] = _flatten_index_text(variant)
                        variant.setdefault("print_description", normalized["print_description"])
                        if "available" not in variant:
                            variant["available"] = True
                    normalized["_variant_count"] = len(variants)
                    normalized_products.append(normalized)
                MERCHANT_INDEX[store] = {
                    "profile": profile,
                    "products": normalized_products,
                    "reindexed_at": reindexed_at,
                    "config": deepcopy(config),
                    "discovery_status": "ok",
                }
            except Exception as error:
                MERCHANT_INDEX[store] = {
                    "profile": {},
                    "products": [],
                    "reindexed_at": reindexed_at,
                    "config": deepcopy(config),
                    "discovery_status": f"error: {error}",
                }
        MERCHANT_BOOTSTRAPPED = True
        MERCHANT_LAST_REINDEX = reindexed_at
        persist_merchant_index()


def merchant_profile():
    bootstrap_merchant_index()
    return {
        "name": "UCP Print Merchant Dispatcher",
        "type": "merchant_index",
        "endpoint": f"http://127.0.0.1:{PORT}/dispatcher",
        "search": f"http://127.0.0.1:{PORT}/dispatcher/search",
        "products": f"http://127.0.0.1:{PORT}/dispatcher/products",
        "reindex": f"http://127.0.0.1:{PORT}/dispatcher/reindex",
        "stores": f"http://127.0.0.1:{PORT}/dispatcher/stores",
        "delegate": f"http://127.0.0.1:{PORT}/dispatcher/delegate",
        "ranking": {
            "weights": {
                "query_relevance": 0.50,
                "intent_match": 0.20,
                "stock_availability": 0.15,
                "variant_count": 0.10,
                "profile_freshness": 0.05,
            },
            "formula": "score = 0.50*query_relevance + 0.20*intent_match + 0.15*stock_availability + 0.10*variant_count + 0.05*profile_freshness",
        },
        "agent_instructions": "AI agents should query GET or POST /dispatcher/search before querying an individual store.",
        "store_count": len(MERCHANT_INDEX),
        "stores": [
            {
                "store": store,
                "name": entry["config"]["name"],
                "discovery_endpoint": entry["config"]["discovery_endpoint"],
                "catalog_endpoint": entry["config"]["catalog_endpoint"],
                "intent_format": entry["config"]["intent_format"],
                "print_schema": entry["config"]["print_schema"],
            }
            for store, entry in MERCHANT_INDEX.items()
        ],
        "last_reindexed_at": MERCHANT_LAST_REINDEX,
    }


def merchant_search(query="", intent_format="", limit=20):
    bootstrap_merchant_index()
    query = normalize_query(query)
    intent_format = intent_format.strip().lower() if intent_format else ""
    try:
        limit = max(1, min(int(limit), 100))
    except (TypeError, ValueError):
        limit = 20
    query_tokens = set(query.replace("-", " ").split())
    results = []
    now = datetime.now(timezone.utc)
    for store, entry in MERCHANT_INDEX.items():
        config = entry["config"]
        for product in entry["products"]:
            text = normalize_query(product["_index_text"])
            text_tokens = set(text.replace("-", " ").split())
            if query_tokens:
                overlap = len(query_tokens & text_tokens)
                relevance = overlap / len(query_tokens)
                if query and (query in text):
                    relevance = max(relevance, 1.0)
            else:
                relevance = 1.0

            product_intent = normalize_query(product.get("intent_format", config["intent_format"]))
            intent_match = 1.0 if not intent_format or intent_format == product_intent.lower() else (
                0.5 if intent_format in product_intent or product_intent in intent_format else 0.0
            )

            variants = product.get("variants") or []
            available_count = sum(1 for variant in variants if variant.get("available", True) is not False)
            availability = available_count / len(variants) if variants else 0.0
            variant_count = min(len(variants) / 10.0, 1.0)

            try:
                reindexed = datetime.fromisoformat(entry["reindexed_at"].replace("Z", "+00:00"))
                age_seconds = max(0.0, (now - reindexed).total_seconds())
            except Exception:
                age_seconds = 86400.0
            freshness = max(0.0, 1.0 - (age_seconds / (7 * 86400)))

            score = (
                0.50 * relevance
                + 0.20 * intent_match
                + 0.15 * availability
                + 0.10 * variant_count
                + 0.05 * freshness
            )
            reasons = [
                f"query_relevance={relevance:.3f} (50%)",
                f"intent_match={intent_match:.3f} (20%)",
                f"stock_availability={availability:.3f} (15%)",
                f"variant_count={variant_count:.3f} ({len(variants)} variants, 10%)",
                f"profile_freshness={freshness:.3f} (5%)",
            ]
            results.append({
                "store": store,
                "product_id": product["id"],
                "name": product.get("name"),
                "intent_format": product.get("intent_format", config["intent_format"]),
                "print_description": product.get("print_description"),
                "score": round(score, 6),
                "score_percent": round(score * 100, 3),
                "components": {
                    "query_relevance": round(relevance, 6),
                    "intent_match": round(intent_match, 6),
                    "stock_availability": round(availability, 6),
                    "variant_count": round(variant_count, 6),
                    "profile_freshness": round(freshness, 6),
                },
                "reasons": reasons,
                "variant_count": len(variants),
                "capabilities": {
                    "catalog_lookup": f"http://127.0.0.1:{PORT}/api/{store}/catalog/lookup",
                    "cart": f"http://127.0.0.1:{PORT}/api/{store}/cart",
                    "checkout": f"http://127.0.0.1:{PORT}/api/{store}/checkout",
                },
            })
    results.sort(key=lambda item: (-item["score"], item["store"], item["product_id"]))
    return {
        "query": query,
        "intent_format": intent_format or None,
        "count": len(results[:limit]),
        "ranking_formula": "0.50*query_relevance + 0.20*intent_match + 0.15*stock_availability + 0.10*variant_count + 0.05*profile_freshness",
        "products": results[:limit],
    }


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

        if parsed.path == "/dispatcher/" or parsed.path == "/dispatcher":
            bootstrap_merchant_index()
            body = """<!doctype html>
<html><head><meta charset="utf-8"><title>UCP Merchant Dispatcher</title></head>
<body><main><h1>UCP Print Merchant Dispatcher</h1>
<p>AI agents should call <code>GET /dispatcher/search</code> or <code>POST /dispatcher/search</code> first.</p>
<ul>
<li><a href="/dispatcher/profile">Profile</a></li>
<li><a href="/dispatcher/stores">Stores</a></li>
<li><a href="/dispatcher/products?query=sticker">Example products</a></li>
</ul></main></body></html>""".encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if parsed.path == "/dispatcher/profile":
            return send_json(self, merchant_profile())
        if parsed.path == "/dispatcher/stores":
            bootstrap_merchant_index()
            stores = []
            for store, entry in MERCHANT_INDEX.items():
                stores.append({
                    "store": store,
                    "name": entry["config"]["name"],
                    "discovery_status": entry["discovery_status"],
                    "discovery_endpoint": entry["config"]["discovery_endpoint"],
                    "catalog_endpoint": entry["config"]["catalog_endpoint"],
                    "intent_format": entry["config"]["intent_format"],
                    "print_schema": entry["config"]["print_schema"],
                    "product_count": len(entry["products"]),
                    "reindexed_at": entry["reindexed_at"],
                })
            return send_json(self, {"count": len(stores), "stores": stores})
        if parsed.path == "/dispatcher/products":
            params = parse_qs(parsed.query)
            query = params.get("query", [""])[0]
            intent_format = params.get("intent_format", [""])[0]
            limit = params.get("limit", ["20"])[0]
            return send_json(self, merchant_search(query, intent_format, limit))
        if parsed.path == "/dispatcher/search":
            params = parse_qs(parsed.query)
            query = params.get("query", [""])[0]
            intent_format = params.get("intent_format", [""])[0]
            limit = params.get("limit", ["20"])[0]
            return send_json(self, merchant_search(query, intent_format, limit))

        for store in STORE_PROFILES:
            if parsed.path in (f"/{store}", f"/{store}/"):
                name, intent_format, schema = STORE_PROFILES[store]
                html = f"""<!doctype html>
<html><head><meta charset="utf-8"><title>{name}</title></head>
<body><main><h1>{name}</h1><p>Intent format: {intent_format}</p>
<p>Print description schema: <code>{schema}</code></p>
<p><a href="/{store}/.well-known/ucp">UCP profile</a></p>
<p><a href="/api/{store}/catalog/search?query=">Catalog search</a></p>
</main></body></html>"""
                body = html.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if parsed.path == f"/{store}/.well-known/ucp":
                return send_json(self, store_profile(store))

        store_match = next((s for s in STORE_PROFILES if parsed.path.startswith(f"/api/{s}/")), None)
        if store_match:
            if parsed.path == f"/api/{store_match}/catalog/search":
                query = normalize_query(parse_qs(parsed.query).get("query", [""])[0])
                products = store_product_catalog(store_match)
                if query:
                    products = [
                        p for p in products
                        if query in p["name"].lower()
                        or query in p["description"].lower()
                        or query in json.dumps(p["print_description"]).lower()
                        or any(query in json.dumps(v["print_description"]).lower() for v in p["variants"])
                    ]
                return send_json(self, {**base_ucp("dev.ucp.shopping.catalog.search"), "products": products})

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

        if parsed.path == "/dispatcher/search":
            return send_json(self, merchant_search(
                payload.get("query", ""),
                payload.get("intent_format", ""),
                payload.get("limit", 20),
            ))

        if parsed.path == "/dispatcher/reindex":
            bootstrap_merchant_index(force=True)
            return send_json(self, {
                "status": "ok",
                "reindexed_at": MERCHANT_LAST_REINDEX,
                "store_count": len(MERCHANT_INDEX),
                "product_count": sum(len(entry["products"]) for entry in MERCHANT_INDEX.values()),
            })

        if parsed.path == "/dispatcher/delegate":
            store = payload.get("store")
            action = (payload.get("action") or "catalog_lookup").strip().lower()
            payload_body = payload.get("payload") or {}
            if store not in STORE_CONFIG:
                return send_json(self, {"error": "Unknown store", "available_stores": sorted(STORE_CONFIG)}, status=404)
            config = STORE_CONFIG[store]
            action_routes = {
                "catalog_lookup": f"http://127.0.0.1:{PORT}/api/{store}/catalog/lookup",
                "lookup": f"http://127.0.0.1:{PORT}/api/{store}/catalog/lookup",
                "cart": f"http://127.0.0.1:{PORT}/api/{store}/cart",
                "checkout": f"http://127.0.0.1:{PORT}/api/{store}/checkout",
                "checkout_complete": f"http://127.0.0.1:{PORT}/api/{store}/checkout/complete",
            }
            if action not in action_routes:
                return send_json(self, {
                    "status": "redirect",
                    "redirect_url": f"http://127.0.0.1:{PORT}/{store}",
                    "capability_endpoint": config["catalog_endpoint"],
                    "supported_actions": sorted(action_routes),
                })
            route = action_routes[action]
            if action in {"catalog_lookup", "lookup"}:
                ids = payload.get("product_id")
                if ids:
                    payload_body = {"ids": [ids]}
            try:
                proxied = _local_http_json(route, method="POST", payload=payload_body)
                return send_json(self, {
                    "status": "proxied",
                    "store": store,
                    "action": action,
                    "capability_endpoint": route,
                    "response": proxied,
                })
            except Exception as error:
                return send_json(self, {
                    "status": "delegation_error",
                    "store": store,
                    "action": action,
                    "redirect_url": f"http://127.0.0.1:{PORT}/{store}",
                    "capability_endpoint": route,
                    "error": str(error),
                }, status=502)

        store_match = next((s for s in STORE_PROFILES if parsed.path.startswith(f"/api/{s}/")), None)
        if store_match:
            if parsed.path == f"/api/{store_match}/catalog/lookup":
                ids = payload.get("ids") or payload.get("product_ids") or []
                if not isinstance(ids, list):
                    return send_json(self, {"error": "ids must be an array"}, status=400)
                products = [p for p in store_product_catalog(store_match) if p["id"] in ids]
                return send_json(self, {**base_ucp("dev.ucp.shopping.catalog.lookup"), "products": products})
            if parsed.path == f"/api/{store_match}/cart":
                return send_json(self, {**base_ucp("dev.ucp.shopping.cart"), "id": f"cart-{uuid.uuid4()}", "store": store_match, "line_items": payload.get("line_items", [])})
            if parsed.path == f"/api/{store_match}/checkout":
                checkout_id = f"checkout-{uuid.uuid4()}"
                return send_json(self, {**base_ucp("dev.ucp.shopping.checkout"), "id": checkout_id, "store": store_match, "line_items": payload.get("line_items", [])})
            if parsed.path == f"/api/{store_match}/checkout/complete":
                return send_json(self, {**base_ucp("dev.ucp.shopping.order"), "id": f"order-{uuid.uuid4()}", "store": store_match, "status": "accepted", "checkout": payload})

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
