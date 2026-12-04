from __future__ import annotations

from pathlib import Path

import pytest

from app.catalog import load_catalog


def test_catalog_loads_sample() -> None:
    catalog = load_catalog(Path("data/products.csv"))
    assert "flyer" in catalog.products
    assert "business_cards" in catalog.products
    assert catalog.get_variant("flyer", "flyer_135gsm").currency == "EUR"


def test_catalog_rejects_bad_columns(tmp_path: Path) -> None:
    path = tmp_path / "products.csv"
    path.write_text("foo,bar\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="columns must match exactly"):
        load_catalog(path)


def test_catalog_rejects_missing_required_field(tmp_path: Path) -> None:
    path = tmp_path / "products.csv"
    path.write_text(
        "product_id,product_title,description,option_id,option_label,width_mm,height_mm,pages,media,color,price_1,price_100,price_1000,currency\n"
        "flyer,Flyer,,opt,Label,148,210,2,coated,cmyk,100,200,300,EUR\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="description is required"):
        load_catalog(path)


def test_catalog_rejects_bad_currency_code(tmp_path: Path) -> None:
    path = tmp_path / "products.csv"
    path.write_text(
        "product_id,product_title,description,option_id,option_label,width_mm,height_mm,pages,media,color,price_1,price_100,price_1000,currency\n"
        "flyer,Flyer,Desc,opt,Label,148,210,2,coated,cmyk,100,200,300,Euro\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="currency must be 3-letter uppercase ISO code"):
        load_catalog(path)