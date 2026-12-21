import json
import unittest
import urllib.request
import urllib.parse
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
PRINT_DESCRIPTION_SCHEMA_ID = "https://org.ucpprint.print/schemas/print/types/print_description.json"
PRODUCT_SCHEMA_ID = "https://org.ucpprint.print/schemas/print/types/product.json"
VARIANT_SCHEMA_ID = "https://org.ucpprint.print/schemas/print/types/variant.json"
ITEM_SCHEMA_ID = "https://org.ucpprint.print/schemas/print/types/item.json"
CATALOG_SEARCH_RESPONSE_OVERLAY_SCHEMA_ID = "https://org.ucpprint.print/schemas/print/types/catalog_search_response_overlay.json"
CATALOG_LOOKUP_RESPONSE_OVERLAY_SCHEMA_ID = "https://org.ucpprint.print/schemas/print/types/catalog_lookup_response_overlay.json"
CART_LINE_ITEM_REQUEST_SCHEMA_ID = "https://org.ucpprint.print/schemas/print/types/cart_line_item_request.json"
CART_LINE_ITEM_RESPONSE_SCHEMA_ID = "https://org.ucpprint.print/schemas/print/types/cart_line_item_response.json"
CHECKOUT_LINE_ITEM_REQUEST_SCHEMA_ID = "https://org.ucpprint.print/schemas/print/types/checkout_line_item_request.json"
CHECKOUT_LINE_ITEM_RESPONSE_SCHEMA_ID = "https://org.ucpprint.print/schemas/print/types/checkout_line_item_response.json"
ORDER_LINE_ITEM_RESPONSE_SCHEMA_ID = "https://org.ucpprint.print/schemas/print/types/order_line_item_response.json"
DETAIL_VARIANT_SCHEMA_ID = "https://org.ucpprint.print/schemas/print/types/detail_variant.json"
DETAIL_PRODUCT_SCHEMA_ID = "https://org.ucpprint.print/schemas/print/types/detail_product.json"
GET_PRODUCT_REQUEST_SCHEMA_ID = "https://org.ucpprint.print/schemas/print/types/get_product_request.json"
GET_PRODUCT_RESPONSE_SCHEMA_ID = "https://org.ucpprint.print/schemas/print/types/get_product_response.json"

SCHEMA_PATHS = [
    PRINT_DIR / "print.json",
    TYPES_DIR / "buyer_print_description.json",
    TYPES_DIR / "supplier_print_description.json",
    TYPES_DIR / "print_upload.json",
    TYPES_DIR / "print_description.json",
    TYPES_DIR / "product.json",
    TYPES_DIR / "variant.json",
    TYPES_DIR / "item.json",
    TYPES_DIR / "catalog_search_response_overlay.json",
    TYPES_DIR / "catalog_lookup_response_overlay.json",
    TYPES_DIR / "cart_line_item_request.json",
    TYPES_DIR / "cart_line_item_response.json",
    TYPES_DIR / "checkout_line_item_request.json",
    TYPES_DIR / "checkout_line_item_response.json",
    TYPES_DIR / "order_line_item_response.json",
    TYPES_DIR / "detail_variant.json",
    TYPES_DIR / "detail_product.json",
    TYPES_DIR / "get_product_request.json",
    TYPES_DIR / "get_product_response.json",
]

EXPECTED_EXAMPLE_FILES = {
    "business_card_checkout_request.json",
    "business_card_checkout_response.json",
    "ptpge_business_card_checkout_request.json",
    "ptpge_business_card_checkout_response.json",
    "ptpge_brochure_checkout_request.json",
    "ptpge_brochure_checkout_response.json",
    "catalog_lookup_production_timing_response.json",
    "catalog_search_request.json",
    "catalog_search_response.json",
    "catalog_lookup_request.json",
    "catalog_lookup_response.json",
    "ptpge_get_product_request.json",
    "ptpge_get_product_response.json",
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

PTPGE_OPERATION_EXAMPLE_FILES = {
    "ptpge_business_card_checkout_request.json",
    "ptpge_business_card_checkout_response.json",
    "ptpge_brochure_checkout_request.json",
    "ptpge_brochure_checkout_response.json",
    "ptpge_get_product_request.json",
    "ptpge_get_product_response.json",
}

PTPGE_PRODUCT_DESCRIPTION_SCHEMA_ID = (
    "https://ptpge.org/v1/schemas/product-description/1.schema.json"
)
XJDF_PRODUCT_DESCRIPTION_SCHEMA_ID = "https://schemas.cip4.org/xjdf/2.2/xjdf.json"

EXAMPLE_TO_OPERATION_REF = {
    "business_card_checkout_request.json": f"{PRINT_SCHEMA_ID}#/$defs/checkout_request",
    "business_card_checkout_response.json": f"{PRINT_SCHEMA_ID}#/$defs/checkout_response",
    "ptpge_business_card_checkout_request.json": f"{PRINT_SCHEMA_ID}#/$defs/checkout_request",
    "ptpge_business_card_checkout_response.json": f"{PRINT_SCHEMA_ID}#/$defs/checkout_response",
    "ptpge_brochure_checkout_request.json": f"{PRINT_SCHEMA_ID}#/$defs/checkout_request",
    "ptpge_brochure_checkout_response.json": f"{PRINT_SCHEMA_ID}#/$defs/checkout_response",
    "catalog_search_request.json": f"{PRINT_SCHEMA_ID}#/$defs/catalog_search_request",
    "catalog_search_response.json": f"{PRINT_SCHEMA_ID}#/$defs/catalog_search_response",
    "catalog_lookup_request.json": f"{PRINT_SCHEMA_ID}#/$defs/catalog_lookup_request",
    "catalog_lookup_response.json": f"{PRINT_SCHEMA_ID}#/$defs/catalog_lookup_response",
    "ptpge_get_product_request.json": f"{PRINT_SCHEMA_ID}#/$defs/get_product_request",
    "ptpge_get_product_response.json": f"{PRINT_SCHEMA_ID}#/$defs/get_product_response",
    "catalog_lookup_production_timing_response.json": f"{PRINT_SCHEMA_ID}#/$defs/catalog_lookup_response",
    "cart_request.json": f"{PRINT_SCHEMA_ID}#/$defs/cart_request",
    "cart_response.json": f"{PRINT_SCHEMA_ID}#/$defs/cart_response",
    "checkout_request.json": f"{PRINT_SCHEMA_ID}#/$defs/checkout_request",
    "checkout_response.json": f"{PRINT_SCHEMA_ID}#/$defs/checkout_response",
    "order_request.json": f"{PRINT_SCHEMA_ID}#/$defs/order_request",
    "order_accepted_production_timing_response.json": f"{PRINT_SCHEMA_ID}#/$defs/order_response",
    "order_response.json": f"{PRINT_SCHEMA_ID}#/$defs/order_response",
    "order_modified_upload_response.json": f"{PRINT_SCHEMA_ID}#/$defs/order_response",
    "order_modified_direct_upload_response.json": f"{PRINT_SCHEMA_ID}#/$defs/order_response",
    "order_rejected_direct_response.json": f"{PRINT_SCHEMA_ID}#/$defs/order_response",
    "order_rejected_belated_cancellation_response.json": f"{PRINT_SCHEMA_ID}#/$defs/order_response",
    "order_belated_approval_request.json": f"{PRINT_SCHEMA_ID}#/$defs/order_request",
    "order_belated_approval_accepted_response.json": f"{PRINT_SCHEMA_ID}#/$defs/order_response",
    "order_belated_approval_change_requested_response.json": f"{PRINT_SCHEMA_ID}#/$defs/order_response",
}

OFFICIAL_SHOPPING_SCHEMA_URIS = [
    "https://ucp.dev/schemas/shopping/types/product.json",
    "https://ucp.dev/schemas/shopping/types/variant.json",
    "https://ucp.dev/schemas/shopping/types/item.json",
    "https://ucp.dev/schemas/shopping/catalog/search/request.json",
    "https://ucp.dev/schemas/shopping/catalog/search/response.json",
    "https://ucp.dev/schemas/shopping/catalog/lookup/request.json",
    "https://ucp.dev/schemas/shopping/catalog/lookup/response.json",
    "https://ucp.dev/schemas/shopping/catalog_lookup.json",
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
    "print_description.json": "org.ucpprint.print.types.print_description",
    "product.json": "org.ucpprint.print.types.product",
    "variant.json": "org.ucpprint.print.types.variant",
    "item.json": "org.ucpprint.print.types.item",
    "catalog_search_response_overlay.json": "org.ucpprint.print.types.catalog_search_response_overlay",
    "catalog_lookup_response_overlay.json": "org.ucpprint.print.types.catalog_lookup_response_overlay",
    "cart_line_item_request.json": "org.ucpprint.print.types.cart_line_item_request",
    "cart_line_item_response.json": "org.ucpprint.print.types.cart_line_item_response",
    "checkout_line_item_request.json": "org.ucpprint.print.types.checkout_line_item_request",
    "checkout_line_item_response.json": "org.ucpprint.print.types.checkout_line_item_response",
    "order_line_item_response.json": "org.ucpprint.print.types.order_line_item_response",
    "detail_variant.json": "org.ucpprint.print.types.detail_variant",
    "detail_product.json": "org.ucpprint.print.types.detail_product",
    "get_product_request.json": "org.ucpprint.print.types.get_product_request",
    "get_product_response.json": "org.ucpprint.print.types.get_product_response",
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


def _find_nested_role_fields(node, path="$"):
    violations = []
    if isinstance(node, dict):
        if "print_description" in node:
            print_description = node["print_description"]
            if isinstance(print_description, dict):
                for role_key in ("buyer_print_description", "supplier_print_description"):
                    if role_key in print_description:
                        violations.append(f"{path}.print_description.{role_key}")
        for key, value in node.items():
            violations.extend(
                _find_nested_role_fields(
                    value,
                    f"{path}.{key}",
                )
            )
    elif isinstance(node, list):
        for index, value in enumerate(node):
            violations.extend(
                _find_nested_role_fields(value, f"{path}[{index}]")
            )
    return violations


def _minimal_shopping_schema(uri: str):
    schema = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": uri,
        "description": "Local permissive stand-in for an official UCP Shopping schema in tests.",
        "type": "object",
        "additionalProperties": True,
    }
    if uri == "https://ucp.dev/schemas/shopping/catalog_lookup.json":
        schema["$defs"] = {
            "detail_product": {
                "type": "object",
                "additionalProperties": True,
            },
            "get_product_request": {
                "type": "object",
                "additionalProperties": True,
            },
            "get_product_response": {
                "type": "object",
                "additionalProperties": True,
            },
        }
    return schema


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
        ptpge_schema_url = "https://ptpge.org/v1/schemas/product-description/1.schema.json"
        with urllib.request.urlopen(ptpge_schema_url, timeout=30) as response:
            cls.ptpge_schema = json.loads(response.read().decode("utf-8"))
        Draft202012Validator.check_schema(cls.ptpge_schema)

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
            (
                PRINT_DESCRIPTION_SCHEMA_ID,
                Resource.from_contents(cls.schemas["print_description.json"]),
            ),
            (PRODUCT_SCHEMA_ID, Resource.from_contents(cls.schemas["product.json"])),
            (VARIANT_SCHEMA_ID, Resource.from_contents(cls.schemas["variant.json"])),
            (ITEM_SCHEMA_ID, Resource.from_contents(cls.schemas["item.json"])),
            (
                CATALOG_SEARCH_RESPONSE_OVERLAY_SCHEMA_ID,
                Resource.from_contents(cls.schemas["catalog_search_response_overlay.json"]),
            ),
            (
                CATALOG_LOOKUP_RESPONSE_OVERLAY_SCHEMA_ID,
                Resource.from_contents(cls.schemas["catalog_lookup_response_overlay.json"]),
            ),
            (
                CART_LINE_ITEM_REQUEST_SCHEMA_ID,
                Resource.from_contents(cls.schemas["cart_line_item_request.json"]),
            ),
            (
                CART_LINE_ITEM_RESPONSE_SCHEMA_ID,
                Resource.from_contents(cls.schemas["cart_line_item_response.json"]),
            ),
            (
                CHECKOUT_LINE_ITEM_REQUEST_SCHEMA_ID,
                Resource.from_contents(cls.schemas["checkout_line_item_request.json"]),
            ),
            (
                CHECKOUT_LINE_ITEM_RESPONSE_SCHEMA_ID,
                Resource.from_contents(cls.schemas["checkout_line_item_response.json"]),
            ),
            (
                ORDER_LINE_ITEM_RESPONSE_SCHEMA_ID,
                Resource.from_contents(cls.schemas["order_line_item_response.json"]),
            ),
            (
                DETAIL_VARIANT_SCHEMA_ID,
                Resource.from_contents(cls.schemas["detail_variant.json"]),
            ),
            (
                DETAIL_PRODUCT_SCHEMA_ID,
                Resource.from_contents(cls.schemas["detail_product.json"]),
            ),
            (
                GET_PRODUCT_REQUEST_SCHEMA_ID,
                Resource.from_contents(cls.schemas["get_product_request.json"]),
            ),
            (
                GET_PRODUCT_RESPONSE_SCHEMA_ID,
                Resource.from_contents(cls.schemas["get_product_response.json"]),
            ),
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

    def test_check_schema_for_all_standalone_schemas(self):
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
                removed_defs = {
                    "product",
                    "variant",
                    "item",
                    "catalog_search_response_overlay",
                    "catalog_lookup_response_overlay",
                    "cart_line_item_request",
                    "cart_line_item_response",
                    "checkout_line_item_request",
                    "checkout_line_item_response",
                    "order_line_item_response",
                }
                self.assertTrue(
                    removed_defs.isdisjoint(print_schema["$defs"]),
                    f"{print_path} still contains standalone $defs",
                )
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

    def test_examples_directory_contains_exactly_27_expected_files(self):
        actual_files = set(self.example_docs.keys())
        self.assertEqual(len(actual_files), 27, "examples directory must contain exactly 27 JSON files")
        self.assertEqual(actual_files, EXPECTED_EXAMPLE_FILES)

    def test_print_description_schema_ids_are_unique_per_example_file(self):
        schema_owner = {}

        for filename, document in self.example_docs.items():
            file_schemas = set()
            for node in _iter_dict_nodes(document):
                print_description = node.get("print_description")
                if not isinstance(print_description, dict):
                    continue
                schema = print_description.get("schema")
                self.assertIsInstance(
                    schema,
                    str,
                    f"{filename} print_description.schema must be a string",
                )
                file_schemas.add(schema)

                parsed_schema = urllib.parse.urlsplit(schema)
                base_schema = urllib.parse.urlunsplit(
                    (parsed_schema.scheme, parsed_schema.netloc, parsed_schema.path, "", "")
                )
                if base_schema == PTPGE_PRODUCT_DESCRIPTION_SCHEMA_ID:
                    self.assertEqual(
                        parsed_schema.fragment,
                        Path(filename).stem,
                        f"{filename} PTPGE schema fragment must identify the example",
                    )
                elif base_schema == XJDF_PRODUCT_DESCRIPTION_SCHEMA_ID:
                    continue
                else:
                    expected_schema = (
                        "https://org.ucpprint.print/schemas/examples/"
                        f"{Path(filename).stem}/print-description/1.0"
                    )
                    self.assertEqual(
                        schema,
                        expected_schema,
                        f"{filename} has an unexpected print_description.schema",
                    )

            if XJDF_PRODUCT_DESCRIPTION_SCHEMA_ID not in file_schemas:
                self.assertLessEqual(
                    len(file_schemas),
                    1,
                    f"{filename} uses multiple print_description.schema IDs",
                )
            for schema in file_schemas:
                if schema == XJDF_PRODUCT_DESCRIPTION_SCHEMA_ID:
                    continue
                previous_owner = schema_owner.setdefault(schema, filename)
                self.assertEqual(
                    previous_owner,
                    filename,
                    f"schema ID {schema} is duplicated by {previous_owner} and {filename}",
                )

    def test_examples_validate_against_print_operation_refs(self):
        for filename, ref in EXAMPLE_TO_OPERATION_REF.items():
            with self.subTest(example=filename, ref=ref):
                self._validate_with_ref(
                    ref,
                    self.example_docs[filename],
                    f"{filename} did not validate against {ref}",
                )

    def test_get_product_detail_narrowing(self):
        request = self.example_docs["ptpge_get_product_request.json"]
        response = self.example_docs["ptpge_get_product_response.json"]

        selected = request.get("selected")
        self.assertIsInstance(selected, list)
        self.assertEqual(
            {(item.get("name"), item.get("id"), item.get("label")) for item in selected},
            {
                ("Format", "format-85x55", "85x55mm"),
                ("Embossing", "embossing-yes", "Yes"),
            },
        )
        self.assertEqual(request.get("preferences"), ["Format", "Embossing"])
        request_buyer = request.get("print_description")
        self.assertIsNotNone(request_buyer)

        product = response.get("product")
        self.assertIsInstance(product, dict)
        self.assertIn("selected", product)
        self.assertIn("options", product)
        product_supplier = product.get("print_description")
        self.assertIsNotNone(product_supplier)

        variants = product.get("variants")
        self.assertIsInstance(variants, list)
        self.assertGreater(len(variants), 0)
        for variant in variants:
            variant_supplier = variant.get("print_description")
            self.assertIsNotNone(variant_supplier)

    def test_ptpge_print_products_validate_against_ptpge_schema(self):
        ptpge_validator = Draft202012Validator(
            self.ptpge_schema,
            format_checker=FORMAT_CHECKER,
        )

        for filename in sorted(PTPGE_OPERATION_EXAMPLE_FILES):
            with self.subTest(example=filename, mode="operation"):
                document = self.example_docs[filename]
                wrappers = []

                def find_print_descriptions(node):
                    if isinstance(node, dict):
                        wrapper = node.get("print_description")
                        if isinstance(wrapper, dict):
                            wrappers.append(wrapper)
                        for value in node.values():
                            find_print_descriptions(value)
                    elif isinstance(node, list):
                        for value in node:
                            find_print_descriptions(value)

                find_print_descriptions(document)
                matching = [
                    wrapper["print_product"]
                    for wrapper in wrappers
                    if "print_product" in wrapper
                ]
                self.assertTrue(matching, f"{filename} must contain direct print_description")
                for print_product in matching:
                    errors = sorted(
                        ptpge_validator.iter_errors(print_product),
                        key=lambda error: error.json_path,
                    )
                    if errors:
                        details = [
                            f"{error.json_path}: {error.message}"
                            for error in errors
                        ]
                        self.fail(
                            f"{filename} print_product did not validate against "
                            f"the PTPGE product-description schema\n" + "\n".join(details)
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

    def test_direct_print_description_shape_and_role_schemas(self):
        for filename, document in self.example_docs.items():
            with self.subTest(example=filename):
                nested_violations = _find_nested_role_fields(document)
                self.assertEqual(
                    nested_violations,
                    [],
                    f"{filename} contains nested buyer/supplier role keys in print_description: "
                    f"{nested_violations}",
                )

                for node in _iter_dict_nodes(document):
                    print_description = node.get("print_description")
                    if print_description is None:
                        continue
                    self.assertIsInstance(
                        print_description,
                        dict,
                        f"{filename} print_description must be an object",
                    )
                    buyer_errors = list(Draft202012Validator(
                        {"$ref": BUYER_SCHEMA_ID},
                        registry=self.registry,
                        format_checker=FORMAT_CHECKER,
                    ).iter_errors(print_description))
                    supplier_errors = list(Draft202012Validator(
                        {"$ref": SUPPLIER_SCHEMA_ID},
                        registry=self.registry,
                        format_checker=FORMAT_CHECKER,
                    ).iter_errors(print_description))
                    self.assertTrue(
                        not buyer_errors or not supplier_errors,
                        f"{filename} contains invalid direct print_description",
                    )

    def test_print_upload_presence_and_shape(self):
        buyer_with_upload = 0
        supplier_with_upload = 0

        for filename, document in self.example_docs.items():
            for node in _iter_dict_nodes(document):
                print_description = node.get("print_description")
                if not isinstance(print_description, dict):
                    continue
                if "print_upload" in print_description:
                    if filename.endswith("_request.json"):
                        buyer_with_upload += 1
                    else:
                        supplier_with_upload += 1
                    self.assertIsInstance(
                        print_description["print_upload"],
                        list,
                        f"{filename} print_upload must be an array",
                    )
                    self.assertGreater(
                        len(print_description["print_upload"]),
                        0,
                        f"{filename} print_upload must not be empty when present",
                    )
                    for upload in print_description["print_upload"]:
                        self._validate_with_ref(
                            UPLOAD_SCHEMA_ID,
                            upload,
                            f"{filename} contains invalid print_upload item",
                        )

        self.assertGreater(
            buyer_with_upload,
            0,
            "at least one example must include buyer print_description.print_upload",
        )
        self.assertGreater(
            supplier_with_upload,
            0,
            "at least one example must include supplier print_description.print_upload",
        )

    def test_rejection_and_business_card_markers(self):
        business_card_request = self.example_docs["business_card_checkout_request.json"]
        business_card_response = self.example_docs["business_card_checkout_response.json"]
        rejected_direct = self.example_docs["order_rejected_direct_response.json"]
        rejected_belated = self.example_docs["order_rejected_belated_cancellation_response.json"]

        request_schema_marker = (
            business_card_request["line_items"][0]["item"]["print_description"]["schema"]
        )
        response_schema_marker = (
            business_card_response["line_items"][0]["item"]["print_description"]["schema"]
        )
        self.assertIn("business_card_checkout_request", request_schema_marker)
        self.assertIn("business_card_checkout_response", response_schema_marker)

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
        supplier = item["print_description"]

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
        supplier = line_item["item"]["print_description"]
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

        supplier = change_line["item"]["print_description"]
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

        self.assertEqual(len(json_stems), 27)
        self.assertEqual(len(markdown_stems), 21)
        ptpge_native_stems = {
            "ptpge_business_card_checkout_request",
            "ptpge_business_card_checkout_response",
            "ptpge_brochure_checkout_request",
            "ptpge_brochure_checkout_response",
            "ptpge_get_product_request",
            "ptpge_get_product_response",
        }
        missing_markdown = (json_stems - ptpge_native_stems) - markdown_stems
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
