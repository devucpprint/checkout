
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from app.catalog import Catalog
from app.clock import Clock
from app.envelope import UCP_VERSION, base_ucp, business_error
from app.errors import IdempotencyConflict
from app.ids import make_id
from app.pricing import PricingError, quote_job_total


@dataclass
class TimedRecord:
    created_at: datetime
    value: dict[str, Any]


@dataclass
class IdempotencyRecord:
    request_hash: str
    response: dict[str, Any]
    created_at: datetime


@dataclass
class InMemoryStore:
    clock: Clock
    catalog: Catalog
    ttl_seconds: int
    max_records: int
    auto_approve_proofs: bool
    checkouts: dict[str, TimedRecord] = field(default_factory=dict)
    rfqs: dict[str, TimedRecord] = field(default_factory=dict)
    orders: dict[str, TimedRecord] = field(default_factory=dict)
    idempotency: dict[str, IdempotencyRecord] = field(default_factory=dict)

    def _now(self) -> datetime:
        return self.clock.now()

    def _iso(self, dt: datetime) -> str:
        return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

    def _from_iso(self, value: str | None) -> datetime | None:
        if not value:
            return None
        return datetime.fromisoformat(value.replace("Z", "+00:00"))

    def _purge(self) -> None:
        cutoff = self._now() - timedelta(seconds=self.ttl_seconds)
        for bucket in (self.checkouts, self.rfqs, self.orders):
            expired = [key for key, record in bucket.items() if record.created_at < cutoff]
            for key in expired:
                bucket.pop(key, None)
            while len(bucket) > self.max_records:
                oldest = min(bucket.items(), key=lambda item: item[1].created_at)[0]
                bucket.pop(oldest, None)

        expired_keys = [key for key, record in self.idempotency.items() if record.created_at < cutoff]
        for key in expired_keys:
            self.idempotency.pop(key, None)
        while len(self.idempotency) > self.max_records:
            oldest = min(self.idempotency.items(), key=lambda item: item[1].created_at)[0]
            self.idempotency.pop(oldest, None)

    def _request_hash(self, operation: str, payload: dict[str, Any]) -> str:
        serialized = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(f"{operation}:{serialized}".encode("utf-8")).hexdigest()

    def check_idempotency(self, key: str | None, operation: str, payload: dict[str, Any]) -> dict[str, Any] | None:
        self._purge()
        if not key:
            return None
        request_hash = self._request_hash(operation, payload)
        existing = self.idempotency.get(key)
        if existing:
            if existing.request_hash != request_hash:
                raise IdempotencyConflict()
            return existing.response
        return None

    def save_idempotency(self, key: str | None, operation: str, payload: dict[str, Any], response: dict[str, Any]) -> None:
        if not key:
            return
        self.idempotency[key] = IdempotencyRecord(
            request_hash=self._request_hash(operation, payload),
            response=response,
            created_at=self._now(),
        )

    def _total_pair(self, amount: int) -> list[dict[str, Any]]:
        return [{"type": "subtotal", "amount": amount}, {"type": "total", "amount": amount}]

    def payment_handlers(self) -> dict[str, list[dict[str, Any]]]:
        return {
            "org.cip4.ucpprint.demo_payment": [
                {
                    "id": "demo",
                    "version": UCP_VERSION,
                    "spec": "https://ucp.dev/2026-08-25/specification/payment/",
                    "schema": "https://ucp.dev/2026-08-25/schemas/payment_handler.json",
                }
            ]
        }

    def create_checkout(self, payload: dict[str, Any]) -> dict[str, Any]:
        self._purge()
        line_entries = payload.get("line_items")
        if not isinstance(line_entries, list) or not line_entries:
            return business_error("error.empty_checkout", "Checkout requires at least one line item")

        checkout_id = make_id("chk")
        line_items: list[dict[str, Any]] = []
        amount = 0
        currencies: set[str] = set()

        for idx, line in enumerate(line_entries, start=1):
            if not isinstance(line, dict):
                return business_error("error.invalid_line_item", f"line_items[{idx - 1}] must be an object")

            item = line.get("item")
            if not isinstance(item, dict):
                return business_error("error.invalid_line_item", f"line_items[{idx - 1}].item is required")

            product_id = item.get("id")
            if not isinstance(product_id, str) or not product_id:
                return business_error("error.product_not_found", f"line_items[{idx - 1}].item.id is required")

            product = self.catalog.products.get(product_id)
            if not product:
                return business_error("error.product_not_found", f"Unknown product id '{product_id}'")

            quantity_raw = line.get("quantity", 1)
            try:
                quantity = int(quantity_raw)
            except (TypeError, ValueError):
                return business_error("error.invalid_quantity", "line item quantity must be an integer")
            if quantity < 1:
                return business_error("error.invalid_quantity", "line item quantity must be >= 1")

            variant = next(iter(product.variants.values()))
            currencies.add(variant.currency)
            if len(currencies) > 1:
                return business_error("error.mixed_currency", "Checkout cannot mix line item currencies")

            line_id = line.get("id") or f"li_{idx}"
            line_price = variant.price_1
            line_total = quantity * line_price
            amount += line_total
            line_print = line.get("print")
            if line_print is not None and not isinstance(line_print, dict):
                return business_error("error.invalid_field", f"line_items[{idx - 1}].print must be an object")

            checkout_line = {
                "id": line_id,
                "item": {"id": product.product_id, "title": product.product_title, "price": line_price},
                "quantity": quantity,
                "totals": self._total_pair(line_total),
            }
            if isinstance(line_print, dict):
                checkout_line["print"] = line_print
            line_items.append(checkout_line)

        currency = next(iter(currencies))
        has_print = any("print" in item for item in line_items)
        checkout: dict[str, Any] = {
            "ucp": base_ucp("success", payment_handlers=self.payment_handlers()),
            "id": checkout_id,
            "status": "incomplete",
            "currency": currency,
            "line_items": line_items,
            "totals": self._total_pair(amount),
            "links": [
                {"type": "terms_of_service", "url": "https://print.example.com/terms"},
                {"type": "privacy_policy", "url": "https://print.example.com/privacy"},
            ],
        }
        if has_print:
            checkout["print"] = {"status": "not_requested", "required_for_complete": True}

        self.checkouts[checkout_id] = TimedRecord(created_at=self._now(), value=checkout)
        return checkout
    def get_checkout(self, checkout_id: str) -> dict[str, Any] | None:
        self._purge()
        record = self.checkouts.get(checkout_id)
        return record.value if record else None

    def _recompute_checkout_totals(self, checkout: dict[str, Any]) -> None:
        amount = 0
        for line in checkout["line_items"]:
            total_entry = next((entry for entry in line["totals"] if entry.get("type") == "total"), None)
            if total_entry:
                amount += int(total_entry["amount"])
        checkout["totals"] = self._total_pair(amount)

    def update_checkout(self, checkout_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        checkout = self.get_checkout(checkout_id)
        if checkout is None:
            return business_error("error.checkout_not_found", "Checkout not found")

        checkout_status = checkout.get("status")
        if checkout_status == "canceled":
            return business_error("error.checkout_canceled", "Canceled checkout cannot be updated")
        if checkout_status == "completed":
            return business_error("error.checkout_completed", "Completed checkout cannot be updated")

        print_payload = payload.get("print")
        if print_payload is not None and not isinstance(print_payload, dict):
            return business_error("error.invalid_field", "print must be an object")

        selected_option_id = (print_payload or {}).get("selected_option_id")
        if selected_option_id is None:
            return checkout

        print_state = checkout.get("print")
        if not print_state or not print_state.get("options"):
            return business_error("error.quote_missing", "No quote options available for selection")

        selected = next((option for option in print_state["options"] if option.get("id") == selected_option_id), None)
        if selected is None:
            return business_error("error.quote_option_missing", "selected_option_id not found in options")

        expires_at = self._from_iso(selected.get("expires_at"))
        if expires_at is None or expires_at <= self._now():
            return business_error("error.quote_expired", "Selected quote option has expired")

        quote_lines = {line["line_item_id"]: line for line in selected.get("line_items", []) if isinstance(line, dict)}
        for checkout_line in checkout["line_items"]:
            quote_line = quote_lines.get(checkout_line["id"])
            if not quote_line:
                continue
            quote_item = quote_line.get("item") or {}
            checkout_line["item"]["price"] = int(quote_item.get("price", checkout_line["item"]["price"]))
            if quote_item.get("title"):
                checkout_line["item"]["title"] = quote_item["title"]
            if quote_item.get("unit_price"):
                checkout_line["item"]["unit_price"] = quote_item["unit_price"]
            else:
                checkout_line["item"].pop("unit_price", None)
            if isinstance(quote_line.get("totals"), list):
                checkout_line["totals"] = quote_line["totals"]

        print_state["status"] = "selected"
        print_state["selected_option_id"] = selected_option_id
        print_state["selected_option"] = selected

        selected_line_ids = {line.get("line_item_id") for line in selected.get("line_items", []) if isinstance(line, dict)}
        all_print_lines_covered = True
        for line in checkout["line_items"]:
            if "print" not in line:
                continue
            specification = (line.get("print") or {}).get("specification")
            if not isinstance(specification, dict) or line.get("id") not in selected_line_ids:
                all_print_lines_covered = False
                break

        checkout["status"] = "ready_for_complete" if all_print_lines_covered else "incomplete"
        self._recompute_checkout_totals(checkout)
        return checkout

    def cancel_checkout(self, checkout_id: str) -> dict[str, Any]:
        checkout = self.get_checkout(checkout_id)
        if checkout is None:
            return business_error("error.checkout_not_found", "Checkout not found")
        if checkout.get("status") == "completed":
            return business_error("error.checkout_completed", "Completed checkout cannot be canceled")
        checkout["status"] = "canceled"
        return checkout

    def complete_checkout(self, checkout_id: str, payload: dict[str, Any], endpoint_base_url: str) -> dict[str, Any]:
        checkout = self.get_checkout(checkout_id)
        if checkout is None:
            return business_error("error.checkout_not_found", "Checkout not found")

        checkout_status = checkout.get("status")
        if checkout_status == "canceled":
            return business_error("error.checkout_canceled", "Canceled checkout cannot be completed")
        if checkout_status == "completed":
            return checkout

        payment = payload.get("payment")
        instruments = (payment or {}).get("instruments") if isinstance(payment, dict) else None
        if not isinstance(instruments, list) or not instruments:
            return business_error("error.payment_missing", "Payment instrument is required")
        if not any(isinstance(item, dict) and item.get("handler_id") == "demo" for item in instruments):
            return business_error("error.payment_handler", "Only handler_id='demo' is accepted in this demo")

        print_state = checkout.get("print")
        if print_state:
            if print_state.get("status") != "selected":
                return business_error("error.quote_not_selected", "Print quote must be selected before completion")
            selected = print_state.get("selected_option") or {}
            if not selected.get("binding"):
                return business_error("error.quote_not_binding", "Selected quote must be binding")
            expires_at = self._from_iso(selected.get("expires_at"))
            if expires_at is None or expires_at <= self._now():
                return business_error("error.quote_expired", "Selected quote option has expired")

            selected_line_ids = {
                line.get("line_item_id")
                for line in selected.get("line_items", [])
                if isinstance(line, dict)
            }
            for line in checkout["line_items"]:
                if "print" not in line:
                    continue
                specification = (line.get("print") or {}).get("specification")
                if not isinstance(specification, dict):
                    return business_error("error.quote_not_selected", "Print line is missing a selected specification")
                if line.get("id") not in selected_line_ids:
                    return business_error("error.quote_not_selected", "Selected quote does not cover all print line items")

        order_id = make_id("ord")
        order = self._build_order(order_id, checkout, endpoint_base_url)
        self.orders[order_id] = TimedRecord(created_at=self._now(), value=order)

        checkout["status"] = "completed"
        checkout["order"] = {"id": order_id, "permalink_url": f"{endpoint_base_url}/orders/{order_id}"}
        return checkout

    def _build_order(self, order_id: str, checkout: dict[str, Any], endpoint_base_url: str) -> dict[str, Any]:
        now = self._now()
        order_lines: list[dict[str, Any]] = []
        for line in checkout["line_items"]:
            qty = int(line["quantity"])
            order_line = {
                "id": line["id"],
                "item": dict(line["item"]),
                "quantity": {"original": qty, "total": qty, "fulfilled": 0},
                "totals": list(line["totals"]),
                "status": "processing",
            }
            if "print" in line:
                order_line["print"] = {
                    "specification": line["print"]["specification"],
                    "content_checks": {
                        "preflight_required": False,
                        "proof_required": True,
                        "proof_timing": "after_order",
                        "approval_required_for_production": True,
                        "approval_status": "pending",
                        "production_hold": True,
                    },
                }
            order_lines.append(order_line)

        order: dict[str, Any] = {
            "ucp": {"version": UCP_VERSION, "status": "success"},
            "id": order_id,
            "checkout_id": checkout["id"],
            "permalink_url": f"{endpoint_base_url}/orders/{order_id}",
            "line_items": order_lines,
            "fulfillment": {"expectations": [], "events": []},
            "currency": checkout["currency"],
            "totals": list(checkout["totals"]),
        }
        if checkout.get("print"):
            selected = checkout["print"]["selected_option"]
            order["print"] = {
                "selected_quote": {"id": selected["id"], "binding": selected["binding"], "expires_at": selected["expires_at"]},
                "printer_confirmation": {"status": "pending"},
                "cancellation": {"status": "not_requested"},
                "production": {
                    "blocked_reasons": ["content_missing", "proof_pending"],
                    "milestones": [
                        {"id": "ms_prepress", "type": "prepress", "status": "pending"},
                        {"id": "ms_print", "type": "printing", "status": "pending"},
                        {"id": "ms_finish", "type": "finishing", "status": "pending"},
                        {"id": "ms_complete", "type": "complete", "status": "pending"},
                    ],
                },
                "workflow": {"created_at": self._iso(now), "production_start_at": None},
            }
        return order
    def get_order(self, order_id: str) -> dict[str, Any] | None:
        self._purge()
        record = self.orders.get(order_id)
        if not record:
            return None
        order = record.value
        self._refresh_order(order)
        return order

    def _set_milestone_status(self, milestone: dict[str, Any], status: str, now_iso: str) -> None:
        if milestone.get("status") != status:
            milestone["status"] = status
            milestone["status_updated_at"] = now_iso

    def _resolve_cancellation(self, order: dict[str, Any], now: datetime, now_iso: str) -> None:
        print_state = order.get("print")
        if not print_state:
            return

        cancellation = print_state.get("cancellation") or {}
        if cancellation.get("status") != "requested":
            return

        requested_at = self._from_iso(cancellation.get("requested_at"))
        if requested_at is None or now < requested_at + timedelta(seconds=3):
            return

        milestones = print_state.get("production", {}).get("milestones", [])
        if milestones and milestones[-1].get("status") == "completed":
            cancellation["status"] = "refused"
            cancellation["responded_at"] = now_iso
            cancellation["reason"] = "Production already complete"
            return

        cancellation["status"] = "accepted"
        cancellation["responded_at"] = now_iso
        for line in order["line_items"]:
            line["quantity"]["total"] = 0
            line["status"] = "removed"

    def _refresh_order(self, order: dict[str, Any]) -> None:
        print_state = order.get("print")
        if not print_state:
            return

        now = self._now()
        now_iso = self._iso(now)
        created_at = self._from_iso(print_state.get("workflow", {}).get("created_at")) or now

        confirmation = print_state["printer_confirmation"]
        if confirmation.get("status") == "pending" and now >= created_at + timedelta(seconds=5):
            confirmation["status"] = "confirmed"
            confirmation["decision_at"] = self._iso(created_at + timedelta(seconds=5))

        self._resolve_cancellation(order, now, now_iso)
        cancellation_status = (print_state.get("cancellation") or {}).get("status")

        blocked_reasons: set[str] = set()
        if cancellation_status == "requested":
            blocked_reasons.add("cancellation_requested")
        if confirmation.get("status") == "refused":
            blocked_reasons.add("printer_refused")

        for line in order["line_items"]:
            line_print = line.get("print")
            if not line_print:
                continue
            content = line_print.get("content")
            checks = line_print.get("content_checks") or {}
            if not content:
                blocked_reasons.add("content_missing")
            if checks.get("approval_status") in {"pending", "rejected", "invalidated"}:
                blocked_reasons.add("proof_pending")

        production = print_state["production"]
        production["blocked_reasons"] = sorted(blocked_reasons)

        if cancellation_status == "accepted":
            for milestone in production["milestones"]:
                self._set_milestone_status(milestone, "failed", now_iso)
            return

        if blocked_reasons or confirmation.get("status") != "confirmed":
            return

        workflow = print_state["workflow"]
        if workflow.get("production_start_at") is None:
            candidate_times = [self._from_iso(confirmation.get("decision_at")) or created_at]
            for line in order["line_items"]:
                line_print = line.get("print")
                if not line_print:
                    continue
                checks = line_print.get("content_checks") or {}
                approved_at = self._from_iso(checks.get("approval_decision_at"))
                if approved_at is not None:
                    candidate_times.append(approved_at)
            workflow["production_start_at"] = self._iso(max(candidate_times))

        start = self._from_iso(workflow["production_start_at"]) or now
        elapsed = (now - start).total_seconds()
        milestones = production["milestones"]
        steps = [0, 5, 10, 15]
        for index, milestone in enumerate(milestones):
            step_start = steps[index]
            if elapsed >= step_start + 5:
                self._set_milestone_status(milestone, "completed", now_iso)
            elif elapsed >= step_start:
                self._set_milestone_status(milestone, "in_progress", now_iso)
            else:
                self._set_milestone_status(milestone, "pending", now_iso)

        if milestones and milestones[-1].get("status") == "completed":
            for line in order["line_items"]:
                if line["quantity"]["total"] > 0:
                    line["quantity"]["fulfilled"] = line["quantity"]["total"]
                    line["status"] = "fulfilled"
    def create_rfq(self, payload: dict[str, Any]) -> dict[str, Any]:
        checkout_id = payload.get("checkout_id")
        checkout = self.get_checkout(checkout_id) if checkout_id else None
        if checkout_id and checkout is None:
            return business_error("error.checkout_not_found", "checkout_id does not exist")
        if checkout is not None and checkout.get("status") == "canceled":
            return business_error("error.checkout_canceled", "Canceled checkout cannot accept RFQs")
        if checkout is not None and checkout.get("status") == "completed":
            return business_error("error.checkout_completed", "Completed checkout cannot accept RFQs")

        request_lines = payload.get("line_items")
        if not isinstance(request_lines, list) or not request_lines:
            return business_error("error.empty_rfq", "RFQ must include at least one line item")

        now = self._now()
        rfq_id = make_id("rfq")
        line_items: list[dict[str, Any]] = []

        for request_line in request_lines:
            if not isinstance(request_line, dict):
                return business_error("error.invalid_line_item", "RFQ line_items entries must be objects")

            line_item_id = request_line.get("line_item_id")
            req_item = request_line.get("item") or {}
            specification = request_line.get("specification") or {}
            compact = specification.get("compact") or {}
            if specification.get("format") != "compact":
                return business_error("error.unsupported_spec", "Only compact specification is supported in demo")

            copies = compact.get("copies")
            try:
                copies = int(copies)
            except (TypeError, ValueError):
                return business_error("error.invalid_copies", "copies must be an integer")

            option_id = None
            selected_options = request_line.get("selected_options") or []
            if selected_options:
                option_id = selected_options[0].get("id")

            product_id = req_item.get("id")
            checkout_quantity = 1
            if checkout:
                matching = next((li for li in checkout["line_items"] if li["id"] == line_item_id), None)
                if matching is None:
                    return business_error("error.line_item_not_found", f"Unknown line_item_id '{line_item_id}'")
                checkout_quantity = int(matching["quantity"])
                if not product_id:
                    product_id = matching["item"]["id"]

            variant = self.catalog.get_variant(product_id, option_id)
            if variant is None:
                return business_error("error.option_not_found", f"Unknown product/option: {product_id}/{option_id}")

            if checkout and checkout.get("currency") != variant.currency:
                return business_error("error.mixed_currency", "RFQ item currency differs from checkout currency")

            try:
                pricing = quote_job_total(variant.price_1, variant.price_100, variant.price_1000, copies)
            except PricingError as exc:
                return business_error("error.invalid_copies", str(exc))

            quoted_item: dict[str, Any] = {
                "id": variant.product_id,
                "title": variant.product_title,
                "price": pricing.total_minor,
            }
            if pricing.include_unit_price:
                quoted_item["unit_price"] = {
                    "amount": variant.price_1000,
                    "currency": variant.currency,
                    "measure": {"unit": "C62", "scale": 0, "display_text": "copies", "value": 1000},
                    "reference": {"unit": "C62", "scale": 0, "display_text": "copies", "value": 1000},
                }

            line_items.append(
                {
                    "line_item_id": line_item_id,
                    "quantity": checkout_quantity,
                    "specification": {
                        "format": "compact",
                        "compact": {
                            "copies": copies,
                            "dimensions_mm": {"width": variant.width_mm, "height": variant.height_mm},
                            "pages": variant.pages,
                            "media": variant.media,
                            "color": {"mode": variant.color},
                        },
                    },
                    "quote_price": pricing.total_minor,
                    "item": quoted_item,
                }
            )

        options = self._make_quote_options(line_items, now)
        response = {
            "id": rfq_id,
            "status": "quoted",
            "response_mode": payload.get("response_mode", "immediate"),
            "checkout_id": checkout_id,
            "line_items": [
                {
                    "line_item_id": li["line_item_id"],
                    "item": li["item"],
                    "specification": li["specification"],
                }
                for li in line_items
            ],
            "options": options,
        }
        if response["response_mode"] == "delayed":
            response["poll_after_seconds"] = 5

        self.rfqs[rfq_id] = TimedRecord(created_at=now, value=response)
        if checkout:
            checkout["print"] = {
                "status": "quoted",
                "response_mode": response["response_mode"],
                "required_for_complete": True,
                "rfq": response,
                "options": options,
            }
            for line in checkout["line_items"]:
                line_print = line.get("print")
                if not line_print:
                    continue
                match = next((quoted for quoted in line_items if quoted["line_item_id"] == line["id"]), None)
                if match:
                    line_print["specification"] = match["specification"]
            checkout["status"] = "incomplete"

        return response

    def _make_quote_options(self, line_items: list[dict[str, Any]], now: datetime) -> list[dict[str, Any]]:
        options: list[dict[str, Any]] = []
        for option_name, factor, expiry_seconds in (("Standard", 1.0, 3600), ("Express", 1.25, 1800)):
            option_line_items = []
            package_total = 0
            for idx, line in enumerate(line_items, start=1):
                job_price = int(round(line["quote_price"] * factor))
                quantity = int(line["quantity"])
                line_total = job_price * quantity
                package_total += line_total
                quote_line = {
                    "id": make_id(f"qli{idx}"),
                    "line_item_id": line["line_item_id"],
                    "item": {**line["item"], "price": job_price},
                    "totals": self._total_pair(line_total),
                }
                option_line_items.append(quote_line)

            options.append(
                {
                    "id": make_id("qopt"),
                    "title": option_name,
                    "binding": True,
                    "expires_at": self._iso(now + timedelta(seconds=expiry_seconds)),
                    "totals": self._total_pair(package_total),
                    "line_items": option_line_items,
                }
            )
        return options

    def get_rfq(self, rfq_id: str) -> dict[str, Any] | None:
        self._purge()
        record = self.rfqs.get(rfq_id)
        return record.value if record else None
    def submit_content(self, order_id: str, line_item_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        order = self.get_order(order_id)
        if order is None:
            return business_error("error.order_not_found", "Order not found")

        line = next((candidate for candidate in order["line_items"] if candidate["id"] == line_item_id), None)
        if not line or "print" not in line:
            return business_error("error.line_item_not_found", "Order line item not found")

        update_method = payload.get("update_method", "add")
        content_version = payload.get("content_version")
        if not isinstance(content_version, str) or not content_version:
            return business_error("error.content_version", "content_version is required")

        content = {
            "delivery_timing": payload.get("delivery_timing", "after_order"),
            "update_method": update_method,
            "content_version": content_version,
            "artifact_id": payload.get("artifact_id") or make_id("art"),
            "asset_uri": payload.get("asset_uri"),
            "status": "received",
            "production_hold_required": True,
            "quote_reassessment": {"status": "pending" if update_method == "replace" else "not_required"},
        }

        if update_method == "replace":
            replaces_artifact_id = payload.get("replaces_artifact_id")
            replaces_content_version = payload.get("replaces_content_version")
            if not replaces_artifact_id or not replaces_content_version:
                return business_error("error.replace_reference", "replace requires replaces_artifact_id and replaces_content_version")
            content["replaces_artifact_id"] = replaces_artifact_id
            content["replaces_content_version"] = replaces_content_version

        line["print"]["content"] = content
        checks = line["print"]["content_checks"]
        checks["approval_status"] = "pending"
        checks["proof_id"] = make_id("proof")
        checks["proof_artifact_id"] = f"proof-{content['artifact_id']}"
        checks["production_hold"] = True
        checks.pop("last_approved_content_version", None)
        checks.pop("approved_artifact_id", None)

        if self.auto_approve_proofs:
            checks["approval_status"] = "approved"
            checks["last_approved_content_version"] = content["content_version"]
            checks["approved_artifact_id"] = checks["proof_artifact_id"]
            checks["approval_decision_at"] = self._iso(self._now())
            checks["production_hold"] = False

        self._refresh_order(order)
        return order["print"]

    def approve_proof(
        self,
        order_id: str,
        line_item_id: str,
        approval_status: str,
        proof_artifact_id: str,
        content_version: str,
        reason: str | None,
    ) -> dict[str, Any]:
        order = self.get_order(order_id)
        if order is None:
            return business_error("error.order_not_found", "Order not found")

        line = next((candidate for candidate in order["line_items"] if candidate["id"] == line_item_id), None)
        if not line or "print" not in line:
            return business_error("error.line_item_not_found", "Order line item not found")

        content = line["print"].get("content") or {}
        if content.get("content_version") != content_version:
            return business_error("error.content_version_mismatch", "content_version does not match latest submitted content")

        checks = line["print"]["content_checks"]
        if checks.get("proof_artifact_id") != proof_artifact_id:
            return business_error("error.proof_mismatch", "Unknown proof_artifact_id")

        if approval_status not in {"approved", "rejected"}:
            return business_error("error.invalid_field", "approval_status must be 'approved' or 'rejected'")

        if approval_status == "approved":
            checks["approval_status"] = "approved"
            checks["last_approved_content_version"] = content_version
            checks["approved_artifact_id"] = proof_artifact_id
            checks["approval_decision_at"] = self._iso(self._now())
            checks["production_hold"] = False
            checks.pop("invalidated_reason", None)
        else:
            checks["approval_status"] = "rejected"
            checks["approval_decision_at"] = self._iso(self._now())
            checks["production_hold"] = True
            if reason:
                checks["invalidated_reason"] = reason

        self._refresh_order(order)
        return order["print"]

    def cancel_order(self, order_id: str, reason: str | None) -> dict[str, Any]:
        order = self.get_order(order_id)
        if order is None:
            return business_error("error.order_not_found", "Order not found")

        print_state = order.get("print")
        if not print_state:
            return business_error("error.not_print_order", "Order does not have print workflow state")

        cancellation = print_state["cancellation"]
        if cancellation.get("status") in {"accepted", "requested"}:
            return print_state

        now_iso = self._iso(self._now())
        cancellation["status"] = "requested"
        cancellation["requested_at"] = now_iso
        cancellation["reason"] = reason or "Requested by buyer"
        cancellation.pop("responded_at", None)

        self._refresh_order(order)
        return print_state
