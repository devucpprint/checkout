from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

EXPECTED_COLUMNS = [
    "product_id",
    "product_title",
    "description",
    "option_id",
    "option_label",
    "width_mm",
    "height_mm",
    "pages",
    "media",
    "color",
    "price_1",
    "price_100",
    "price_1000",
    "currency",
]


@dataclass(frozen=True)
class CatalogVariant:
    product_id: str
    product_title: str
    description: str
    option_id: str
    option_label: str
    width_mm: float
    height_mm: float
    pages: int
    media: str
    color: str
    price_1: int
    price_100: int
    price_1000: int
    currency: str


@dataclass(frozen=True)
class CatalogProduct:
    product_id: str
    product_title: str
    description: str
    variants: dict[str, CatalogVariant]


class Catalog:
    def __init__(self, products: dict[str, CatalogProduct]) -> None:
        self.products = products

    def get_variant(self, product_id: str, option_id: str | None = None) -> CatalogVariant | None:
        product = self.products.get(product_id)
        if not product:
            return None
        if option_id:
            return product.variants.get(option_id)
        return next(iter(product.variants.values()))


def _must_int(value: str, column: str, row_num: int) -> int:
    try:
        result = int(value)
    except ValueError as exc:
        raise ValueError(f"Row {row_num}: {column} must be integer") from exc
    if result < 0:
        raise ValueError(f"Row {row_num}: {column} must be >= 0")
    return result


def _must_float(value: str, column: str, row_num: int) -> float:
    try:
        result = float(value)
    except ValueError as exc:
        raise ValueError(f"Row {row_num}: {column} must be numeric") from exc
    if result <= 0:
        raise ValueError(f"Row {row_num}: {column} must be > 0")
    return result


def load_catalog(path: Path) -> Catalog:
    if not path.exists():
        raise ValueError(f"Catalog CSV not found: {path}")

    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != EXPECTED_COLUMNS:
            raise ValueError(
                f"Catalog CSV columns must match exactly: {','.join(EXPECTED_COLUMNS)}"
            )

        products: dict[str, CatalogProduct] = {}
        for row_num, row in enumerate(reader, start=2):
            for column in EXPECTED_COLUMNS:
                value = (row.get(column) or "").strip()
                if value == "":
                    raise ValueError(f"Row {row_num}: {column} is required")

            variant = CatalogVariant(
                product_id=row["product_id"].strip(),
                product_title=row["product_title"].strip(),
                description=row["description"].strip(),
                option_id=row["option_id"].strip(),
                option_label=row["option_label"].strip(),
                width_mm=_must_float(row["width_mm"], "width_mm", row_num),
                height_mm=_must_float(row["height_mm"], "height_mm", row_num),
                pages=_must_int(row["pages"], "pages", row_num),
                media=row["media"].strip(),
                color=row["color"].strip(),
                price_1=_must_int(row["price_1"], "price_1", row_num),
                price_100=_must_int(row["price_100"], "price_100", row_num),
                price_1000=_must_int(row["price_1000"], "price_1000", row_num),
                currency=row["currency"].strip(),
            )

            if variant.pages <= 0:
                raise ValueError(f"Row {row_num}: pages must be > 0")
            if len(variant.currency) != 3 or not variant.currency.isalpha() or variant.currency.upper() != variant.currency:
                raise ValueError(f"Row {row_num}: currency must be 3-letter uppercase ISO code")

            existing = products.get(variant.product_id)
            if existing is None:
                products[variant.product_id] = CatalogProduct(
                    product_id=variant.product_id,
                    product_title=variant.product_title,
                    description=variant.description,
                    variants={variant.option_id: variant},
                )
                continue

            if variant.option_id in existing.variants:
                raise ValueError(
                    f"Row {row_num}: duplicate option_id '{variant.option_id}' for product '{variant.product_id}'"
                )
            if existing.product_title != variant.product_title:
                raise ValueError(f"Row {row_num}: inconsistent product_title for {variant.product_id}")
            if existing.description != variant.description:
                raise ValueError(f"Row {row_num}: inconsistent description for {variant.product_id}")

            existing.variants[variant.option_id] = variant

        if not products:
            raise ValueError("Catalog CSV must contain at least one product row")

    return Catalog(products)