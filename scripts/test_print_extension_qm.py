#!/usr/bin/env python3
"""Focused QM tests for print extension/service schema defects."""

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urldefrag, urljoin
from urllib.request import urlopen

try:
  from jsonschema import Draft202012Validator
  from referencing import Registry, Resource
  from referencing.jsonschema import DRAFT202012
except Exception as exc:  # pragma: no cover - explicit dependency gate
  raise SystemExit(
    "Missing required dependency `jsonschema`. Install it in this environment before running "
    f"scripts/test_print_extension_qm.py. Original error: {exc}"
  )


REPO_ROOT = Path(__file__).resolve().parent.parent
SCHEMA_ROOT = REPO_ROOT / "source" / "schemas"
SERVICE_ROOT = REPO_ROOT / "source" / "services" / "print"
FIXTURE_ROOT = SCHEMA_ROOT / "print" / "tests"
UCP_PINNED_SCHEMA_PREFIX = "https://ucp.dev/2026-08-25/schemas/"


def _read_json(path: Path) -> dict:
  return json.loads(path.read_text(encoding="utf-8"))


def _iter_refs(value):
  if isinstance(value, dict):
    ref = value.get("$ref")
    if isinstance(ref, str):
      yield ref
    for item in value.values():
      for nested in _iter_refs(item):
        yield nested
  elif isinstance(value, list):
    for item in value:
      for nested in _iter_refs(item):
        yield nested


def _resolve_ref_uri(ref: str, base_uri: str) -> str:
  return urldefrag(urljoin(base_uri, ref))[0]


def _fetch_remote_schema(uri: str) -> dict:
  try:
    with urlopen(uri, timeout=30) as response:
      payload = response.read().decode("utf-8")
  except (URLError, TimeoutError, ValueError) as exc:
    raise RuntimeError(f"Failed to resolve remote schema: {uri}. Error: {exc}")
  try:
    return json.loads(payload)
  except json.JSONDecodeError as exc:
    raise RuntimeError(f"Remote schema is not valid JSON: {uri}. Error: {exc}")


def _build_store() -> dict:
  store: dict[str, dict] = {}
  for path in SCHEMA_ROOT.rglob("*.json"):
    schema = _read_json(path)
    if "$schema" not in schema and "$id" not in schema:
      continue
    store[path.as_uri()] = schema
    schema_id = schema.get("$id")
    if isinstance(schema_id, str):
      store[schema_id] = schema
  for path in SERVICE_ROOT.glob("*.json"):
    store[path.as_uri()] = _read_json(path)
  return store


def _collect_remote_ucp_schemas(seed_store: dict[str, dict]) -> dict[str, dict]:
  remote_store: dict[str, dict] = {}
  queue: list[tuple[str, dict]] = []
  for uri, doc in seed_store.items():
    if isinstance(doc, dict):
      queue.append((uri, doc))

  scanned: set[str] = set()
  while queue:
    base_uri, document = queue.pop(0)
    marker = f"{base_uri}::{id(document)}"
    if marker in scanned:
      continue
    scanned.add(marker)

    for ref in _iter_refs(document):
      resolved_uri = _resolve_ref_uri(ref, base_uri)
      if not resolved_uri.startswith(UCP_PINNED_SCHEMA_PREFIX):
        continue
      if resolved_uri in remote_store:
        continue

      fetched = _fetch_remote_schema(resolved_uri)
      remote_store[resolved_uri] = fetched
      fetched_id = fetched.get("$id")
      if isinstance(fetched_id, str):
        remote_store[fetched_id] = fetched
        queue.append((fetched_id, fetched))
      queue.append((resolved_uri, fetched))

  return remote_store


STORE = _build_store()
STORE.update(_collect_remote_ucp_schemas(STORE))
REGISTRY = Registry()
for uri, schema in STORE.items():
  REGISTRY = REGISTRY.with_resource(uri, Resource.from_contents(schema, default_specification=DRAFT202012))


def _validator_for_schema_file(schema_path: Path) -> Draft202012Validator:
  schema = _read_json(schema_path)
  if "$id" not in schema:
    schema = {"$id": schema_path.as_uri(), **schema}
  return Draft202012Validator(schema, registry=REGISTRY)


def _validator_for_fragment(fragment: dict, base_uri: str) -> Draft202012Validator:
  return Draft202012Validator({"$id": base_uri, "allOf": [fragment]}, registry=REGISTRY)


def _assert_fixture_valid(
  testcase: unittest.TestCase, schema_rel: str, fixture_name: str, expected_valid: bool
) -> None:
  schema_path = SCHEMA_ROOT / schema_rel
  fixture_path = FIXTURE_ROOT / fixture_name
  validator = _validator_for_schema_file(schema_path)
  instance = _read_json(fixture_path)
  errors = sorted(validator.iter_errors(instance), key=lambda e: e.json_path)
  is_valid = not errors
  if expected_valid != is_valid:
    detail = "; ".join(error.message for error in errors[:3]) or "unexpected success"
    testcase.fail(
      f"{fixture_name} against {schema_rel} expected valid={expected_valid}, got {is_valid}. {detail}"
    )


def _validate_with_ucp_schema(
  schema_rel: str, fixture_name: str, op: str, direction: str
) -> tuple[bool, bool, str]:
  ucp_schema_bin = shutil.which("ucp-schema")
  if not ucp_schema_bin:
    return False, False, "ucp-schema binary not found in PATH"

  schema_path = SCHEMA_ROOT / schema_rel
  fixture_path = FIXTURE_ROOT / fixture_name
  direction_flag = "--request" if direction == "request" else "--response"
  cmd = [
    ucp_schema_bin,
    "validate",
    "--schema",
    str(schema_path),
    "--op",
    op,
    direction_flag,
    str(fixture_path)
  ]

  completed = subprocess.run(cmd, capture_output=True, text=True, cwd=REPO_ROOT, check=False)
  output = (completed.stdout or "") + (completed.stderr or "")
  return True, completed.returncode == 0, output.strip()


class PrintFixtureValidationTests(unittest.TestCase):
  def test_product_spec_fixtures(self) -> None:
    _assert_fixture_valid(self, "print/types/product_specification.json", "product_spec_compact.valid.json", True)
    _assert_fixture_valid(self, "print/types/product_specification.json", "product_spec_xjdf.valid.json", True)
    _assert_fixture_valid(self, "print/types/product_specification.json", "product_spec_both.invalid.json", False)
    _assert_fixture_valid(self, "print/types/product_specification.json", "product_spec_neither.invalid.json", False)

  def test_checkout_gate_fixtures(self) -> None:
    checkout_schema = SCHEMA_ROOT / "print" / "print.json"
    checkout = _read_json(checkout_schema)
    checkout_fragment = {
      "$id": checkout_schema.as_uri(),
      "$ref": "#/$defs/dev.ucp.shopping.checkout",
      "$defs": checkout["$defs"]
    }
    validator = Draft202012Validator(checkout_fragment, registry=REGISTRY)
    valid_instance = _read_json(FIXTURE_ROOT / "checkout_ready_regular.valid.json")
    invalid_instance = _read_json(FIXTURE_ROOT / "checkout_ready_print_missing_quote.invalid.json")
    non_c62_quantity_unit_instance = _read_json(FIXTURE_ROOT / "checkout_ready_print_non_c62_quantity_unit.invalid.json")
    selected_instance = _read_json(FIXTURE_ROOT / "checkout_ready_print.valid.json")
    mixed_instance = _read_json(FIXTURE_ROOT / "checkout_ready_mixed_print.valid.json")
    self.assertTrue(list(validator.iter_errors(invalid_instance)))
    self.assertTrue(list(validator.iter_errors(non_c62_quantity_unit_instance)))
    self.assertFalse(list(validator.iter_errors(valid_instance)))
    self.assertFalse(list(validator.iter_errors(selected_instance)))
    self.assertFalse(list(validator.iter_errors(mixed_instance)))

  def test_quote_package_fixtures(self) -> None:
    _assert_fixture_valid(self, "print/types/quote_package.json", "quote_package_selected.valid.json", True)
    _assert_fixture_valid(
      self,
      "print/types/quote_package.json",
      "quote_package_invalidated_with_selection.invalid.json",
      False,
    )

  def test_quote_line_item_option_shapes(self) -> None:
    _assert_fixture_valid(
      self,
      "print/types/quote_line_item.json",
      "quote_line_item_with_options.valid.json",
      True,
    )
    _assert_fixture_valid(
      self,
      "print/types/quote_line_item.json",
      "quote_line_item_malformed_option.invalid.json",
      False,
    )
    _assert_fixture_valid(
      self,
      "print/types/quote_line_item.json",
      "quote_line_item_non_c62_quantity_unit.invalid.json",
      True,
    )

  def test_content_delivery_lifecycle(self) -> None:
    _assert_fixture_valid(self, "print/types/content_delivery.json", "content_delivery_replace_request.valid.json", True)
    _assert_fixture_valid(self, "print/types/content_delivery.json", "content_delivery_replace_pending_hold.valid.json", True)
    _assert_fixture_valid(
      self,
      "print/types/content_delivery.json",
      "content_delivery_replace_pending_without_hold.invalid.json",
      False,
    )
    _assert_fixture_valid(
      self,
      "print/types/content_delivery.json",
      "content_delivery_replace_completed_released.valid.json",
      True,
    )

  def test_content_check_lifecycle(self) -> None:
    _assert_fixture_valid(
      self,
      "print/types/content_check_requirement.json",
      "content_check_required_pending_with_hold.valid.json",
      True,
    )
    _assert_fixture_valid(
      self,
      "print/types/content_check_requirement.json",
      "content_check_required_pending_without_hold.invalid.json",
      False,
    )
    _assert_fixture_valid(
      self,
      "print/types/content_check_requirement.json",
      "content_check_approved_release.valid.json",
      True,
    )

  def test_quote_request_response_fixtures_raw_schema(self) -> None:
    _assert_fixture_valid(
      self,
      "print/types/quote_request.json",
      "quote_request_response_delayed_poll.valid.json",
      True,
    )
    _assert_fixture_valid(
      self,
      "print/types/quote_request.json",
      "quote_request_response_delayed_missing_followup.invalid.json",
      False,
    )

  def test_quote_request_create_fixture_request_projection(self) -> None:
    available, is_valid, output = _validate_with_ucp_schema(
      "print/types/quote_request.json",
      "quote_request_create_delayed.valid.json",
      "create",
      "request",
    )
    if not available:
      self.fail(output)
    self.assertTrue(is_valid, output or "Expected request fixture to validate against resolved request schema")


class PrintServiceContractTests(unittest.TestCase):
  def _service_doc(self, name: str) -> tuple[dict, str]:
    path = SERVICE_ROOT / name
    return _read_json(path), path.as_uri()

  def test_service_info_version_present(self) -> None:
    for service_name in ("rest.openapi.json", "mcp.openrpc.json"):
      service_doc, _ = self._service_doc(service_name)
      info = service_doc.get("info", {})
      self.assertIsInstance(info.get("version"), str)
      self.assertTrue(info["version"])

  def test_order_print_state_error_branch_is_not_exclusive(self) -> None:
    error_payload = {
      "ucp": {"version": "2026-01-23", "status": "error", "payment_handlers": {}},
      "messages": [
        {
          "type": "error",
          "code": "error.unknown",
          "content": "Workflow unavailable",
          "severity": "recoverable"
        }
      ]
    }

    for service_name in ("rest.openapi.json", "mcp.openrpc.json"):
      service_doc, base_uri = self._service_doc(service_name)
      result_schema = service_doc["components"]["schemas"]["order_print_state_result"]
      self.assertIn("anyOf", result_schema)
      validator = _validator_for_fragment(result_schema, base_uri)
      errors = list(validator.iter_errors(error_payload))
      self.assertEqual([], errors, msg=f"{service_name}: {errors[0].message if errors else ''}")

  def test_quote_request_create_fixture_matches_advertised_request_schemas(self) -> None:
    request_fixture = _read_json(FIXTURE_ROOT / "quote_request_create_delayed.valid.json")
    for service_name in ("rest.openapi.json", "mcp.openrpc.json"):
      service_doc, base_uri = self._service_doc(service_name)
      request_schema = service_doc["components"]["schemas"]["quote_request_request"]
      validator = _validator_for_fragment(request_schema, base_uri)
      errors = list(validator.iter_errors(request_fixture))
      self.assertEqual([], errors, msg=f"{service_name}: {errors[0].message if errors else ''}")

  def test_quote_request_response_fixture_matches_advertised_response_schemas(self) -> None:
    response_fixture = _read_json(FIXTURE_ROOT / "quote_request_response_delayed_poll.valid.json")
    for service_name in ("rest.openapi.json", "mcp.openrpc.json"):
      service_doc, base_uri = self._service_doc(service_name)
      response_schema = service_doc["components"]["schemas"]["quote_request_response"]
      validator = _validator_for_fragment(response_schema, base_uri)
      errors = list(validator.iter_errors(response_fixture))
      self.assertEqual([], errors, msg=f"{service_name}: {errors[0].message if errors else ''}")

  def test_quote_request_result_requires_response_fields_for_success(self) -> None:
    rest_doc, base_uri = self._service_doc("rest.openapi.json")
    response_schema = rest_doc["components"]["schemas"]["quote_request_response"]
    validator = _validator_for_fragment(response_schema, base_uri)

    incomplete_success = {
      "response_mode": "immediate",
      "line_items": [
        {
          "line_item_id": "li_print",
          "specification": {
            "format": "compact",
            "compact": {
              "copies": 1,
              "dimensions_mm": {"width": 1, "height": 1},
              "pages": 1,
              "media": "paper",
              "color": {"mode": "bw"}
            }
          }
        }
      ]
    }
    errors = list(validator.iter_errors(incomplete_success))
    self.assertTrue(errors, "Expected missing id/status success payload to fail quote_request_response validation")


if __name__ == "__main__":
  unittest.main(verbosity=2)
