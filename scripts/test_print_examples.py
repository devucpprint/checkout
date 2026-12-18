import json
import unittest
from pathlib import Path

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError
from referencing import Registry, Resource


ROOT_DIR = Path(__file__).resolve().parents[1]
PRINT_DIR = ROOT_DIR / "source" / "schemas" / "print"
TYPES_DIR = PRINT_DIR / "types"
EXAMPLES_DIR = PRINT_DIR / "examples"

PRINT_SCHEMA_ID = "https://ucp.dev/schemas/print/print.json"
BUYER_SCHEMA_ID = "https://ucp.dev/schemas/print/types/buyer_print_description.json"
SUPPLIER_SCHEMA_ID = "https://ucp.dev/schemas/print/types/supplier_print_description.json"
UPLOAD_SCHEMA_ID = "https://ucp.dev/schemas/print/types/print_upload.json"

SCHEMA_PATHS = [
    PRINT_DIR / "print.json",
    TYPES_DIR / "buyer_print_description.json",
    TYPES_DIR / "supplier_print_description.json",
    TYPES_DIR / "print_upload.json",
]

EXPECTED_EXAMPLE_FILES = {
    "business_card_checkout_request.json",
    "business_card_checkout_response.json",
    "catalog_search_request.json",
    "catalog_search_response.json",
    "catalog_lookup_request.json",
    "catalog_lookup_response.json",
    "cart_request.json",
    "cart_response.json",
    "checkout_request.json",
    "checkout_response.json",
    "order_request.json",
    "order_response.json",
    "order_rejected_direct_response.json",
    "order_rejected_belated_cancellation_response.json",
}

EXAMPLE_TO_OPERATION_REF = {
    "business_card_checkout_request.json": f"{PRINT_SCHEMA_ID}#/$defs/checkout/properties/request",
    "business_card_checkout_response.json": f"{PRINT_SCHEMA_ID}#/$defs/checkout/properties/response",
    "catalog_search_request.json": f"{PRINT_SCHEMA_ID}#/$defs/catalog/properties/search/properties/request",
    "catalog_search_response.json": f"{PRINT_SCHEMA_ID}#/$defs/catalog/properties/search/properties/response",
    "catalog_lookup_request.json": f"{PRINT_SCHEMA_ID}#/$defs/catalog/properties/lookup/properties/request",
    "catalog_lookup_response.json": f"{PRINT_SCHEMA_ID}#/$defs/catalog/properties/lookup/properties/response",
    "cart_request.json": f"{PRINT_SCHEMA_ID}#/$defs/cart/properties/request",
    "cart_response.json": f"{PRINT_SCHEMA_ID}#/$defs/cart/properties/response",
    "checkout_request.json": f"{PRINT_SCHEMA_ID}#/$defs/checkout/properties/request",
    "checkout_response.json": f"{PRINT_SCHEMA_ID}#/$defs/checkout/properties/response",
    "order_request.json": f"{PRINT_SCHEMA_ID}#/$defs/order/properties/request",
    "order_response.json": f"{PRINT_SCHEMA_ID}#/$defs/order/properties/response",
    "order_rejected_direct_response.json": f"{PRINT_SCHEMA_ID}#/$defs/order/properties/response",
    "order_rejected_belated_cancellation_response.json": f"{PRINT_SCHEMA_ID}#/$defs/order/properties/response",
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
        if "buyer_print_description" in node and "supplier_print_description" in node:
            violations.append(path)
        for key, value in node.items():
            violations.extend(_find_mixed_role_objects(value, f"{path}.{key}"))
    elif isinstance(node, list):
        for index, value in enumerate(node):
            violations.extend(_find_mixed_role_objects(value, f"{path}[{index}]"))
    return violations


def _minimal_shopping_schema(uri: str):
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": uri,
        "description": "Local permissive stand-in for an official UCP Shopping schema in tests.",
        "type": "object",
        "additionalProperties": True,
    }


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
        validator = Draft202012Validator({"$ref": ref}, registry=self.registry)
        errors = sorted(validator.iter_errors(instance), key=lambda error: error.json_path)
        if errors:
            details = [f"{error.json_path}: {error.message}" for error in errors]
            self.fail(f"{message}\n" + "\n".join(details))

    def test_check_schema_for_all_four_schemas(self):
        for schema_path in SCHEMA_PATHS:
            with self.subTest(schema=schema_path.name):
                Draft202012Validator.check_schema(self.schemas[schema_path.name])

    def test_examples_directory_contains_exactly_14_expected_files(self):
        actual_files = set(self.example_docs.keys())
        self.assertEqual(len(actual_files), 14, "examples directory must contain exactly 14 JSON files")
        self.assertEqual(actual_files, EXPECTED_EXAMPLE_FILES)

    def test_examples_validate_against_print_operation_refs(self):
        for filename, ref in EXAMPLE_TO_OPERATION_REF.items():
            with self.subTest(example=filename, ref=ref):
                self._validate_with_ref(
                    ref,
                    self.example_docs[filename],
                    f"{filename} did not validate against {ref}",
                )

    def test_absolute_type_refs_validate_buyer_supplier_and_upload(self):
        buyer_payload = {
            "schema": "https://vendor.example.com/schemas/print/sample/1.0",
            "data": {"intent": "buyer"},
            "print_upload": [{"url": "https://uploads.example.com/buyer-file.pdf"}],
        }
        supplier_payload = {
            "schema": "https://vendor.example.com/schemas/print/sample/1.0",
            "data": {"intent": "supplier"},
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
            {"$ref": UPLOAD_SCHEMA_ID}, registry=self.registry
        )
        with self.assertRaises(ValidationError):
            invalid_upload_validator.validate({"first_page": 0})

    def test_role_mutual_exclusivity_in_examples(self):
        for filename, document in self.example_docs.items():
            with self.subTest(example=filename):
                violations = _find_mixed_role_objects(document)
                self.assertEqual(
                    violations,
                    [],
                    f"{filename} contains mixed buyer/supplier role fields at: {violations}",
                )

    def test_print_upload_presence_and_shape(self):
        buyer_with_upload = 0
        supplier_with_upload = 0

        for filename, document in self.example_docs.items():
            for node in _iter_dict_nodes(document):
                buyer = node.get("buyer_print_description")
                supplier = node.get("supplier_print_description")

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
            business_card_request["line_items"][0]["item"]["buyer_print_description"]["schema"]
        )
        response_schema_marker = (
            business_card_response["line_items"][0]["item"]["supplier_print_description"][
                "schema"
            ]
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


if __name__ == "__main__":
    unittest.main()
