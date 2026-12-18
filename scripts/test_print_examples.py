import json
import unittest
from datetime import datetime, timezone
from pathlib import Path

from jsonschema import Draft202012Validator, FormatChecker
from jsonschema.exceptions import ValidationError
from referencing import Registry, Resource


ROOT_DIR = Path(__file__).resolve().parents[1]
PRINT_DIR = ROOT_DIR / "source" / "schemas" / "print"
TYPES_DIR = PRINT_DIR / "types"
EXAMPLES_DIR = PRINT_DIR / "examples"

PRINT_SCHEMA_ID = "https://org.ucpprint.print/schemas/print/print.json"
BUYER_SCHEMA_ID = "https://org.ucpprint.print/schemas/print/types/buyer_print_description.json"
SUPPLIER_SCHEMA_ID = "https://org.ucpprint.print/schemas/print/types/supplier_print_description.json"
UPLOAD_SCHEMA_ID = "https://org.ucpprint.print/schemas/print/types/print_upload.json"

SCHEMA_PATHS = [
    PRINT_DIR / "print.json",
    TYPES_DIR / "buyer_print_description.json",
    TYPES_DIR / "supplier_print_description.json",
    TYPES_DIR / "print_upload.json",
]

EXPECTED_EXAMPLE_FILES = {
    "business_card_checkout_request.json",
    "business_card_checkout_response.json",
    "catalog_lookup_production_timing_response.json",
    "catalog_search_request.json",
    "catalog_search_response.json",
    "catalog_lookup_request.json",
    "catalog_lookup_response.json",
    "cart_request.json",
    "cart_response.json",
    "checkout_request.json",
    "checkout_response.json",
    "order_request.json",
    "order_accepted_production_timing_response.json",
    "order_response.json",
    "order_modified_upload_response.json",
    "order_modified_direct_upload_response.json",
    "order_rejected_direct_response.json",
    "order_rejected_belated_cancellation_response.json",
    "order_belated_approval_request.json",
    "order_belated_approval_accepted_response.json",
    "order_belated_approval_change_requested_response.json",
}

EXAMPLE_TO_OPERATION_REF = {
    "business_card_checkout_request.json": f"{PRINT_SCHEMA_ID}#/$defs/checkout/properties/request",
    "business_card_checkout_response.json": f"{PRINT_SCHEMA_ID}#/$defs/checkout/properties/response",
    "catalog_search_request.json": f"{PRINT_SCHEMA_ID}#/$defs/catalog/properties/search/properties/request",
    "catalog_search_response.json": f"{PRINT_SCHEMA_ID}#/$defs/catalog/properties/search/properties/response",
    "catalog_lookup_request.json": f"{PRINT_SCHEMA_ID}#/$defs/catalog/properties/lookup/properties/request",
    "catalog_lookup_response.json": f"{PRINT_SCHEMA_ID}#/$defs/catalog/properties/lookup/properties/response",
    "catalog_lookup_production_timing_response.json": f"{PRINT_SCHEMA_ID}#/$defs/catalog/properties/lookup/properties/response",
    "cart_request.json": f"{PRINT_SCHEMA_ID}#/$defs/cart/properties/request",
    "cart_response.json": f"{PRINT_SCHEMA_ID}#/$defs/cart/properties/response",
    "checkout_request.json": f"{PRINT_SCHEMA_ID}#/$defs/checkout/properties/request",
    "checkout_response.json": f"{PRINT_SCHEMA_ID}#/$defs/checkout/properties/response",
    "order_request.json": f"{PRINT_SCHEMA_ID}#/$defs/order/properties/request",
    "order_accepted_production_timing_response.json": f"{PRINT_SCHEMA_ID}#/$defs/order/properties/response",
    "order_response.json": f"{PRINT_SCHEMA_ID}#/$defs/order/properties/response",
    "order_modified_upload_response.json": f"{PRINT_SCHEMA_ID}#/$defs/order/properties/response",
    "order_modified_direct_upload_response.json": f"{PRINT_SCHEMA_ID}#/$defs/order/properties/response",
    "order_rejected_direct_response.json": f"{PRINT_SCHEMA_ID}#/$defs/order/properties/response",
    "order_rejected_belated_cancellation_response.json": f"{PRINT_SCHEMA_ID}#/$defs/order/properties/response",
    "order_belated_approval_request.json": f"{PRINT_SCHEMA_ID}#/$defs/order/properties/request",
    "order_belated_approval_accepted_response.json": f"{PRINT_SCHEMA_ID}#/$defs/order/properties/response",
    "order_belated_approval_change_requested_response.json": f"{PRINT_SCHEMA_ID}#/$defs/order/properties/response",
}

OFFICIAL_SHOPPING_SCHEMA_URIS = [
    "https://ucp.dev/schemas/shopping/types/product.json",
    "https://ucp.dev/schemas/shopping/types/variant.json",
    "https://ucp.dev/schemas/shopping/types/item.json",
    "https://ucp.dev/schemas/shopping/catalog/search/request.json",
    "https://ucp.dev/schemas/shopping/catalog/search/response.json",
    "https://ucp.dev/schemas/shopping/catalog/lookup/request.json",
    "https://ucp.dev/schemas/shopping/catalog/lookup/response.json",
    "https://ucp.dev/schemas/shopping/cart/request.json",
    "https://ucp.dev/schemas/shopping/cart/response.json",
    "https://ucp.dev/schemas/shopping/checkout/request.json",
    "https://ucp.dev/schemas/shopping/checkout/response.json",
    "https://ucp.dev/schemas/shopping/order/request.json",
    "https://ucp.dev/schemas/shopping/order/response.json",
]
EXPIRES_AT_EXAMPLE_MIN = datetime(2026, 12, 18, 0, 0, 0, tzinfo=timezone.utc)
FORMAT_CHECKER = FormatChecker()
EXAMPLE_STORE_DIR = ROOT_DIR / "example_print_store"
EXAMPLE_PROFILE_PATH = EXAMPLE_STORE_DIR / "ucp-profile.json"
PRINT_TYPE_NAMES = {
    "buyer_print_description.json": "org.ucpprint.print.types.buyer_print_description",
    "supplier_print_description.json": "org.ucpprint.print.types.supplier_print_description",
    "print_upload.json": "org.ucpprint.print.types.print_upload",
}


def _load_json(path: Path):
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


def _iter_dict_nodes(node):
    if isinstance(node, dict):
        yield node
        for value in node.values():
            for child in _iter_dict_nodes(value):
                yield child
    elif isinstance(node, list):
        for value in node:
            for child in _iter_dict_nodes(value):
                yield child


def _find_mixed_role_objects(node, path="$"):
    violations = []
    if isinstance(node, dict):
        wrapper = node.get("print_description")
        if (
            isinstance(wrapper, dict)
            and "buyer_print_description" in wrapper
            and "supplier_print_description" in wrapper
        ):
            violations.append(path)
        for key, value in node.items():
            violations.extend(_find_mixed_role_objects(value, f"{path}.{key}"))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            violations.extend(_find_mixed_role_objects(value, f"{path}[{index}]"))
    return violations


def _find_direct_role_fields(node, path="$", inside_print_description=False):
    violations = []
    if isinstance(node, dict):
        if not inside_print_description:
            for role_key in ("buyer_print_description", "supplier_print_description"):
                if role_key in node:
                    violations.append(f"{path}.{role_key}")
        for key, value in node.items():
            if key == "print_description" and isinstance(value, dict):
                child_inside_wrapper = True
            else:
                child_inside_wrapper = False
            violations.extend(
                _find_direct_role_fields(
                    value,
                    f"{path}.{key}",
                    inside_print_description=child_inside_wrapper,
                )
            )
    elif isinstance(node, list):
        for index, value in enumerate(node):
            violations.extend(
                _find_direct_role_fields(
                    value,
                    f"{path}[{index}]",
                    inside_print_description=inside_print_description,
                )
            )
    return violations


def _minimal_shopping_schema(uri: str):
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": uri,
        "description": "Local permissive stand-in for an official UCP Shopping schema in tests.",
        "type": "object",
        "additionalProperties": True,
    }


def _parse_rfc3339_datetime(value: str):
    normalized = value.replace("Z", "+00:00")
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        raise ValueError("datetime must include timezone offset")
    return parsed.astimezone(timezone.utc)


class TestPrintExamples(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schemas = {path.name: _load_json(path) for path in SCHEMA_PATHS}
        cls.example_docs = {
            path.name: _load_json(path) for path in sorted(EXAMPLES_DIR.glob("*.json"))
        }

        resources = [
            (PRINT_SCHEMA_ID, Resource.from_contents(cls.schemas["print.json"])),
            (
                BUYER_SCHEMA_ID,
                Resource.from_contents(cls.schemas["buyer_print_description.json"]),
            ),
            (
                SUPPLIER_SCHEMA_ID,
                Resource.from_contents(cls.schemas["supplier_print_description.json"]),
            ),
            (UPLOAD_SCHEMA_ID, Resource.from_contents(cls.schemas["print_upload.json"])),
        ]
        resources.extend(
            (uri, Resource.from_contents(_minimal_shopping_schema(uri)))
            for uri in OFFICIAL_SHOPPING_SCHEMA_URIS
        )
        cls.registry = Registry().with_resources(resources)

    def _validate_with_ref(self, ref: str, instance, message: str):
        validator = Draft202012Validator(
            {"$ref": ref}, registry=self.registry, format_checker=FORMAT_CHECKER
        )
        errors = sorted(validator.iter_errors(instance), key=lambda error: error.json_path)
        if errors:
            details = [f"{error.json_path}: {error.message}" for error in errors]
            self.fail(f"{message}\n" + "\n".join(details))

    def test_check_schema_for_all_four_schemas(self):
        for schema_path in SCHEMA_PATHS:
            with self.subTest(schema=schema_path.name):
                Draft202012Validator.check_schema(self.schemas[schema_path.name])

    def test_candidate_print_ids_names_and_official_shopping_refs(self):
        print_paths = [
            ROOT_DIR / "source" / "schemas" / "print" / "print.json",
            EXAMPLE_STORE_DIR / "schemas" / "print" / "print.json",
        ]
        for print_path in print_paths:
            print_schema = _load_json(print_path)
            with self.subTest(schema=str(print_path)):
                self.assertEqual(
                    print_schema["$id"],
                    "https://org.ucpprint.print/schemas/print/print.json",
                )
                self.assertEqual(print_schema["name"], "org.ucpprint.print")
                for node in _iter_dict_nodes(print_schema):
                    if "$ref" in node and "schemas/shopping" in node["$ref"]:
                        self.assertTrue(
                            node["$ref"].startswith("https://ucp.dev/"),
                            f"{print_path} contains a non-official Shopping ref: {node['$ref']}",
                        )

        type_paths = [
            (ROOT_DIR / "source" / "schemas" / "print" / "types", "source"),
            (EXAMPLE_STORE_DIR / "schemas" / "print" / "types", "example store"),
        ]
        for types_dir, copy_name in type_paths:
            for filename, expected_name in PRINT_TYPE_NAMES.items():
                type_schema = _load_json(types_dir / filename)
                with self.subTest(copy=copy_name, schema=filename):
                    self.assertEqual(
                        type_schema["$id"],
                        f"https://org.ucpprint.print/schemas/print/types/{filename}",
                    )
                    self.assertEqual(type_schema["name"], expected_name)

    def test_profile_candidate_metadata_when_present(self):
        if not EXAMPLE_PROFILE_PATH.exists():
            self.skipTest("example print store ucp-profile.json is not present")

        profile = _load_json(EXAMPLE_PROFILE_PATH)
        capabilities = profile["ucp"]["capabilities"]
        self.assertIn("org.ucpprint.print", capabilities)
        print_capabilities = capabilities["org.ucpprint.print"]
        self.assertEqual(len(print_capabilities), 1)
        print_capability = print_capabilities[0]

        expected_extends = {
            "dev.ucp.shopping.catalog.search",
            "dev.ucp.shopping.catalog.lookup",
            "dev.ucp.shopping.cart",
            "dev.ucp.shopping.checkout",
            "dev.ucp.shopping.order",
        }
        self.assertEqual(set(print_capability["extends"]), expected_extends)
        self.assertEqual(
            print_capability["config"],
            {
                "candidate": True,
                "officially_registered": False,
                "namespace": "org.ucpprint.print",
                "migration": "adopt official UCP identifiers if accepted",
            },
        )

    def test_examples_directory_contains_exactly_21_expected_files(self):
        actual_files = set(self.example_docs.keys())
        self.assertEqual(len(actual_files), 21, "examples directory must contain exactly 21 JSON files")
        self.assertEqual(actual_files, EXPECTED_EXAMPLE_FILES)

    def test_examples_validate_against_print_operation_refs(self):
        for filename, ref in EXAMPLE_TO_OPERATION_REF.items():
            with self.subTest(example=filename, ref=ref):
                self._validate_with_ref(
                    ref,
                    self.example_docs[filename],
                    f"{filename} did not validate against {ref}",
                )

    def test_response_examples_have_simulation_disclaimer_markers(self):
        terms_url = "https://org.ucpprint.print/legal/simulation-only"
        policy_type = "org.ucpprint.print.policy.simulation"
        policy_description = (
            "All prices, availability, schedules, fulfillment options, order states, "
            "and acceptance responses are illustrative simulations. No offer, contract, "
            "warranty, or legally binding obligation is created; no payment or "
            "production commitment is made; and any reliance is at the user's sole risk."
        )

        for filename, document in self.example_docs.items():
            if not filename.endswith("_response.json"):
                continue

            with self.subTest(example=filename):
                links = document.get("links")
                self.assertIsInstance(links, list, f"{filename} links must be an array")
                terms_links = [
                    link
                    for link in links
                    if isinstance(link, dict)
                    and link.get("type") == "terms_of_service"
                    and link.get("url") == terms_url
                ]
                self.assertEqual(
                    len(terms_links),
                    1,
                    f"{filename} must contain one terms_of_service simulation link",
                )
                self.assertEqual(
                    terms_links[0].get("title"),
                    "Simulation Disclaimer - Not Legally Binding",
                )

                capability = document.get("ucp", {}).get("capability", "")
                is_policy_object = (
                    "catalog" in capability
                    or "cart" in capability
                    or "checkout" in capability
                    or "order" in capability
                    or "products" in document
                    or "checkout_id" in document
                )
                if is_policy_object:
                    policies = document.get("policies")
                    self.assertIsInstance(
                        policies, list, f"{filename} policies must be an array"
                    )
                    simulation_policies = [
                        policy
                        for policy in policies
                        if isinstance(policy, dict)
                        and policy.get("type") == policy_type
                        and policy.get("description") == policy_description
                        and policy.get("url") == terms_url
                    ]
                    self.assertEqual(
                        len(simulation_policies),
                        1,
                        f"{filename} must contain one simulation policy",
                    )

    def test_absolute_type_refs_validate_buyer_supplier_and_upload(self):
        buyer_payload = {
            "schema": "https://vendor.example.com/schemas/print/sample/1.0",
            "print_product": {"intent": "buyer"},
            "print_upload": [{"url": "https://uploads.example.com/buyer-file.pdf"}],
        }
        supplier_payload = {
            "schema": "https://vendor.example.com/schemas/print/sample/1.0",
            "print_product": {"intent": "supplier"},
            "print_upload": [{"url": "https://uploads.example.com/supplier-file.pdf"}],
        }
        upload_payload = {
            "url": "https://uploads.example.com/file.pdf",
            "product_part": "cover",
            "first_page": 0,
            "last_page": 3,
        }

        self._validate_with_ref(BUYER_SCHEMA_ID, buyer_payload, "buyer payload must validate")
        self._validate_with_ref(
            SUPPLIER_SCHEMA_ID, supplier_payload, "supplier payload must validate"
        )
        self._validate_with_ref(UPLOAD_SCHEMA_ID, upload_payload, "upload payload must validate")

        invalid_upload_validator = Draft202012Validator(
            {"$ref": UPLOAD_SCHEMA_ID}, registry=self.registry, format_checker=FORMAT_CHECKER
        )
        with self.assertRaises(ValidationError):
            invalid_upload_validator.validate({"first_page": 0})

    def test_examples_expires_at_fields_are_future_rfc3339_datetimes(self):
        found_expires_at = 0

        for filename, document in self.example_docs.items():
            for node in _iter_dict_nodes(document):
                if "expires_at" not in node:
                    continue
                found_expires_at += 1
                expires_at = node["expires_at"]
                self.assertIsInstance(expires_at, str, f"{filename} expires_at must be a string")
                try:
                    parsed = _parse_rfc3339_datetime(expires_at)
                except ValueError as error:
                    self.fail(f"{filename} has invalid expires_at '{expires_at}': {error}")
                self.assertGreater(
                    parsed,
                    EXPIRES_AT_EXAMPLE_MIN,
                    f"{filename} expires_at must be after 2026-12-18T00:00:00Z",
                )

        self.assertGreater(found_expires_at, 0, "at least one example should include expires_at")

    def test_role_mutual_exclusivity_in_examples(self):
        for filename, document in self.example_docs.items():
            with self.subTest(example=filename):
                violations = _find_mixed_role_objects(document)
                self.assertEqual(
                    violations,
                    [],
                    f"{filename} contains mixed buyer/supplier role fields at: {violations}",
                )

    def test_print_description_wrapper_shape_and_role_schemas(self):
        for filename, document in self.example_docs.items():
            with self.subTest(example=filename):
                direct_violations = _find_direct_role_fields(document)
                self.assertEqual(
                    direct_violations,
                    [],
                    f"{filename} contains direct buyer/supplier fields outside print_description: "
                    f"{direct_violations}",
                )

                for node in _iter_dict_nodes(document):
                    wrapper = node.get("print_description")
                    if wrapper is None:
                        continue
                    self.assertIsInstance(
                        wrapper,
                        dict,
                        f"{filename} print_description must be an object",
                    )
                    buyer = wrapper.get("buyer_print_description")
                    supplier = wrapper.get("supplier_print_description")
                    if buyer is not None:
                        self._validate_with_ref(
                            BUYER_SCHEMA_ID,
                            buyer,
                            f"{filename} contains invalid buyer_print_description",
                        )
                    if supplier is not None:
                        self._validate_with_ref(
                            SUPPLIER_SCHEMA_ID,
                            supplier,
                            f"{filename} contains invalid supplier_print_description",
                        )

    def test_print_upload_presence_and_shape(self):
        buyer_with_upload = 0
        supplier_with_upload = 0

        for filename, document in self.example_docs.items():
            for node in _iter_dict_nodes(document):
                wrapper = node.get("print_description")
                if not isinstance(wrapper, dict):
                    continue
                buyer = wrapper.get("buyer_print_description")
                supplier = wrapper.get("supplier_print_description")

                if isinstance(buyer, dict) and "print_upload" in buyer:
                    buyer_with_upload += 1
                    self.assertIsInstance(
                        buyer["print_upload"],
                        list,
                        f"{filename} buyer print_upload must be an array",
                    )
                    self.assertGreater(
                        len(buyer["print_upload"]),
                        0,
                        f"{filename} buyer print_upload must not be empty when present",
                    )
                    for upload in buyer["print_upload"]:
                        self._validate_with_ref(
                            UPLOAD_SCHEMA_ID,
                            upload,
                            f"{filename} contains invalid buyer print_upload item",
                        )

                if isinstance(supplier, dict) and "print_upload" in supplier:
                    supplier_with_upload += 1
                    self.assertIsInstance(
                        supplier["print_upload"],
                        list,
                        f"{filename} supplier print_upload must be an array",
                    )
                    self.assertGreater(
                        len(supplier["print_upload"]),
                        0,
                        f"{filename} supplier print_upload must not be empty when present",
                    )
                    for upload in supplier["print_upload"]:
                        self._validate_with_ref(
                            UPLOAD_SCHEMA_ID,
                            upload,
                            f"{filename} contains invalid supplier print_upload item",
                        )

        self.assertGreater(
            buyer_with_upload,
            0,
            "at least one example must include buyer_print_description.print_upload",
        )
        self.assertGreater(
            supplier_with_upload,
            0,
            "at least one example must include supplier_print_description.print_upload",
        )

    def test_rejection_and_business_card_markers(self):
        business_card_request = self.example_docs["business_card_checkout_request.json"]
        business_card_response = self.example_docs["business_card_checkout_response.json"]
        rejected_direct = self.example_docs["order_rejected_direct_response.json"]
        rejected_belated = self.example_docs["order_rejected_belated_cancellation_response.json"]

        request_schema_marker = (
            business_card_request["line_items"][0]["item"]["print_description"]
            ["buyer_print_description"]["schema"]
        )
        response_schema_marker = (
            business_card_response["line_items"][0]["item"]["print_description"]
            ["supplier_print_description"]["schema"]
        )
        self.assertIn("business-card", request_schema_marker)
        self.assertIn("business-card", response_schema_marker)

        direct_codes = {message.get("code") for message in rejected_direct.get("messages", [])}
        belated_codes = {message.get("code") for message in rejected_belated.get("messages", [])}
        self.assertIn("preflight_failed", direct_codes)
        self.assertIn("preflight_failed_after_acceptance", belated_codes)
        self.assertIn("belated_supplier_cancellation", belated_codes)
        self.assertEqual(
            rejected_direct.get("fulfillment", {}).get("status"),
            "cancelled",
        )
        self.assertEqual(
            rejected_belated.get("fulfillment", {}).get("status"),
            "cancelled",
        )

        rejected_codes = {message.get("code") for message in rejected_direct.get("messages", [])}
        self.assertIn("preflight_issue_missing_bleed", rejected_codes)
        self.assertIn("preflight_issue_low_resolution", rejected_codes)
        rejected_warnings = {
            message.get("code")
            for message in rejected_direct.get("messages", [])
            if message.get("type") == "warning"
            and message.get("path") == "$.line_items[0]"
        }
        self.assertIn("preflight_issue_missing_bleed", rejected_warnings)
        self.assertIn("preflight_issue_low_resolution", rejected_warnings)
        rejected_media = rejected_direct.get("media", [])
        self.assertTrue(
            any(
                item.get("type") == "image"
                and item.get("url", "").endswith("/preflight-report.pdf")
                for item in rejected_media
            )
        )

    def test_modified_upload_order_example(self):
        filename = "order_modified_upload_response.json"
        document = self.example_docs[filename]

        line_item = document["line_items"][0]
        item = line_item["item"]
        supplier = item["print_description"]["supplier_print_description"]

        self.assertEqual(line_item["status"], "processing")
        self.assertEqual(
            line_item["quantity"],
            {"original": 1, "total": 1, "fulfilled": 0},
        )
        self.assertEqual(document["fulfillment"]["status"], "processing")

        print_product = supplier["print_product"]
        issued_at = print_product["issued_at"]
        self.assertEqual(print_product["code"], "modified_file_required")
        self.assertIn("issued_at", print_product)

        print_upload = supplier["print_upload"]
        self.assertIsInstance(print_upload, list)
        self.assertEqual(len(print_upload), 1)
        upload = print_upload[0]
        expires_delta = (
            _parse_rfc3339_datetime(upload["expires_at"])
            - _parse_rfc3339_datetime(issued_at)
        )
        self.assertEqual(expires_delta.total_seconds(), 900)

        adjustments = document["adjustments"]
        adjustment_types = {adjustment.get("type") for adjustment in adjustments}
        self.assertIn("modification_requested", adjustment_types)
        self.assertNotIn("cancellation", adjustment_types)
        modification = next(
            adjustment
            for adjustment in adjustments
            if adjustment.get("type") == "modification_requested"
        )
        self.assertEqual(modification["status"], "pending")

        messages = document["messages"]
        matching_messages = [
            message
            for message in messages
            if message.get("code") == "modified_file_required"
            and message.get("path") == "$.line_items[0]"
        ]
        self.assertEqual(len(matching_messages), 1)
        self.assertEqual(
            matching_messages[0]["content"],
            "Please upload a modified file; the presigned URL expires in 15 minutes.",
        )
        self.assertIn(matching_messages[0]["type"], {"warning", "error"})
        self.assertEqual(matching_messages[0].get("severity"), "requires_buyer_input")

        self.assertNotEqual(line_item["status"], "removed")
        self.assertNotEqual(document["fulfillment"]["status"], "cancelled")

    def test_modified_direct_upload_order_example(self):
        filename = "order_modified_direct_upload_response.json"
        document = self.example_docs[filename]

        line_item = document["line_items"][0]
        supplier = line_item["item"]["print_description"]["supplier_print_description"]
        print_product = supplier["print_product"]

        self.assertEqual(line_item["status"], "processing")
        self.assertEqual(
            line_item["quantity"],
            {"original": 1, "total": 1, "fulfilled": 0},
        )
        self.assertEqual(document["fulfillment"]["status"], "processing")
        self.assertEqual(print_product["code"], "modified_file_required_direct")
        self.assertEqual(print_product["issued_at"], "2026-12-18T19:13:45Z")

        print_upload = supplier["print_upload"]
        self.assertEqual(len(print_upload), 1)
        upload = print_upload[0]
        self.assertEqual(upload["product_part"], "body")
        self.assertEqual(upload["first_page"], 0)
        self.assertEqual(upload["last_page"], 3)
        expires_delta = (
            _parse_rfc3339_datetime(upload["expires_at"])
            - _parse_rfc3339_datetime(print_product["issued_at"])
        )
        self.assertEqual(expires_delta.total_seconds(), 900)

        modification = next(
            adjustment
            for adjustment in document["adjustments"]
            if adjustment.get("type") == "modification_requested"
        )
        self.assertEqual(modification["status"], "pending")
        self.assertEqual(modification["line_items"][0]["quantity"], 0)

        matching_messages = [
            message
            for message in document["messages"]
            if message.get("code") == "modified_file_required_direct"
            and message.get("path") == "$.line_items[0]"
        ]
        self.assertEqual(len(matching_messages), 1)
        self.assertEqual(matching_messages[0]["severity"], "requires_buyer_input")
        self.assertIn("15 minutes", matching_messages[0]["content"])

        modified_codes = {message.get("code") for message in document.get("messages", [])}
        self.assertIn("preflight_issue_missing_bleed", modified_codes)
        self.assertIn("preflight_issue_low_resolution", modified_codes)
        modified_warnings = {
            message.get("code")
            for message in document.get("messages", [])
            if message.get("type") == "warning"
            and message.get("path") == "$.line_items[0]"
        }
        self.assertIn("preflight_issue_missing_bleed", modified_warnings)
        self.assertIn("preflight_issue_low_resolution", modified_warnings)
        modified_media = document.get("media", [])
        self.assertTrue(
            any(
                item.get("type") == "image"
                and item.get("url", "").endswith("/preflight-report.pdf")
                for item in modified_media
            )
        )

        self.assertNotEqual(line_item["status"], "removed")
        self.assertNotEqual(document["fulfillment"]["status"], "cancelled")

    def test_belated_supplier_proof_approval_examples(self):
        request = self.example_docs["order_belated_approval_request.json"]
        accepted = self.example_docs["order_belated_approval_accepted_response.json"]
        change_requested = self.example_docs[
            "order_belated_approval_change_requested_response.json"
        ]

        proof_url = "https://proofs.example.com/print/order-5006/line-1/supplier-proof.pdf"
        for document in (request, accepted, change_requested):
            media = document.get("media", [])
            self.assertTrue(
                any(
                    item.get("type") == "image"
                    and item.get("url") == proof_url
                    and item.get("name") == "Supplier Proof"
                    for item in media
                )
            )

        actions = request.get("actions", {})
        approval_actions = actions.get("org.ucpprint.print.proof.approve", [])
        self.assertGreater(len(approval_actions), 0)
        self.assertEqual(approval_actions[0].get("id"), "approve-supplier-proof")
        request_codes = {message.get("code") for message in request.get("messages", [])}
        self.assertIn("proof_approval_required", request_codes)

        accepted_line = accepted["line_items"][0]
        self.assertEqual(accepted_line["status"], "processing")
        self.assertEqual(
            accepted_line["quantity"],
            {"original": 1, "total": 1, "fulfilled": 0},
        )
        self.assertEqual(accepted["fulfillment"]["status"], "in_production")
        approval = next(
            adjustment
            for adjustment in accepted["adjustments"]
            if adjustment.get("type") == "approval"
        )
        self.assertEqual(approval["status"], "completed")
        self.assertEqual(approval["description"], "supplier_proof_approved")
        self.assertEqual(approval["line_items"][0]["quantity"], 0)
        self.assertNotIn("org.ucpprint.print.proof.approve", accepted.get("actions", {}))

        change_line = change_requested["line_items"][0]
        self.assertEqual(change_line["status"], "processing")
        self.assertEqual(
            change_line["quantity"],
            {"original": 1, "total": 1, "fulfilled": 0},
        )
        self.assertEqual(change_requested["fulfillment"]["status"], "processing")
        modification = next(
            adjustment
            for adjustment in change_requested["adjustments"]
            if adjustment.get("type") == "modification_requested"
        )
        self.assertEqual(modification["status"], "pending")
        self.assertEqual(modification["line_items"][0]["quantity"], 0)

        supplier = change_line["item"]["print_description"]["supplier_print_description"]
        upload = supplier["print_upload"][0]
        issued_at = supplier["print_product"]["issued_at"]
        expires_delta = (
            _parse_rfc3339_datetime(upload["expires_at"])
            - _parse_rfc3339_datetime(issued_at)
        )
        self.assertEqual(expires_delta.total_seconds(), 900)

        matching_messages = [
            message
            for message in change_requested["messages"]
            if message.get("code") == "modified_file_required"
            and message.get("path") == "$.line_items[0]"
        ]
        self.assertEqual(len(matching_messages), 1)
        self.assertEqual(matching_messages[0]["severity"], "requires_buyer_input")
        self.assertIn("15 minutes", matching_messages[0]["content"])

        change_types = {
            adjustment.get("type") for adjustment in change_requested["adjustments"]
        }
        self.assertNotIn("cancellation", change_types)
        self.assertNotEqual(change_line["status"], "removed")
        self.assertNotEqual(change_requested["fulfillment"]["status"], "cancelled")
        self.assertNotIn("org.ucpprint.print.proof.approve", change_requested.get("actions", {}))

    def test_production_timing_catalog_and_order_examples(self):
        catalog_doc = self.example_docs["catalog_lookup_production_timing_response.json"]
        order_doc = self.example_docs["order_accepted_production_timing_response.json"]

        product_ids = {product.get("id") for product in catalog_doc.get("products", [])}
        self.assertIn("prod-business-cards", product_ids)
        self.assertIn("prod-brochure-4-page", product_ids)

        expected_option_ids = {
            "opt-production-1-day",
            "opt-production-3-day",
            "opt-production-7-day",
        }
        expected_dates = {
            "opt-production-1-day": "2026-12-19T12:00:00Z",
            "opt-production-3-day": "2026-12-21T12:00:00Z",
            "opt-production-7-day": "2026-12-25T12:00:00Z",
        }
        expected_fees_by_product = {
            "prod-business-cards": {
                "opt-production-1-day": 2000,
                "opt-production-3-day": 1000,
                "opt-production-7-day": 0,
            },
            "prod-brochure-4-page": {
                "opt-production-1-day": 3500,
                "opt-production-3-day": 1500,
                "opt-production-7-day": 0,
            },
        }

        for product in catalog_doc.get("products", []):
            self.assertIn("title", product)
            self.assertIn("description", product)
            self.assertIn("price_range", product)

            variants = product.get("variants", [])
            self.assertGreater(len(variants), 0)
            for variant in variants:
                methods = variant.get("fulfillment", {}).get("methods", [])
                self.assertGreater(len(methods), 0)
                production_methods = [method for method in methods if method.get("type") == "production"]
                self.assertGreater(
                    len(production_methods),
                    0,
                    f"{product.get('id')} variant must include a production fulfillment method",
                )
                for method in production_methods:
                    options = method.get("options", [])
                    option_ids = {option.get("id") for option in options}
                    self.assertEqual(option_ids, expected_option_ids)
                    for option in options:
                        option_id = option.get("id")
                        self.assertEqual(
                            option.get("earliest_fulfillment_time"),
                            expected_dates[option_id],
                        )
                        self.assertEqual(
                            option.get("latest_fulfillment_time"),
                            expected_dates[option_id],
                        )
                        totals = option.get("totals", [])
                        self.assertEqual(len(totals), 1)
                        self.assertEqual(totals[0].get("type"), "fee")
                        self.assertIsInstance(totals[0].get("amount"), int)
                        self.assertEqual(
                            totals[0].get("amount"),
                            expected_fees_by_product[product.get("id")][option_id],
                        )

        order_totals = order_doc.get("totals", [])
        fee_total = next((entry for entry in order_totals if entry.get("type") == "fee"), None)
        self.assertIsNotNone(fee_total)
        self.assertEqual(fee_total.get("amount"), 2000)

        method_groups = order_doc.get("fulfillment", {}).get("methods", [{}])[0].get("groups", [])
        selected_ids = {group.get("selected_option_id") for group in method_groups}
        self.assertIn("opt-production-1-day", selected_ids)
        self.assertIn("opt-production-7-day", selected_ids)

    def test_every_json_example_has_matching_markdown_documentation(self):
        json_stems = {path.stem for path in EXAMPLES_DIR.glob("*.json")}
        markdown_stems = {path.stem for path in EXAMPLES_DIR.glob("*.md")}

        self.assertEqual(len(json_stems), 21)
        missing_markdown = json_stems - markdown_stems
        orphan_markdown = markdown_stems - json_stems

        self.assertEqual(
            missing_markdown,
            set(),
            f"JSON examples missing Markdown documentation: {sorted(missing_markdown)}",
        )
        self.assertEqual(
            orphan_markdown,
            set(),
            f"Markdown files without matching JSON examples: {sorted(orphan_markdown)}",
        )


if __name__ == "__main__":
    unittest.main()
