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

def test_catalog_rejects_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="Catalog CSV not found"):
        load_catalog(tmp_path / "missing.csv")


def test_catalog_rejects_non_numeric_fields(tmp_path: Path) -> None:
    path = tmp_path / "products.csv"
    path.write_text(
        "product_id,product_title,description,option_id,option_label,width_mm,height_mm,pages,media,color,price_1,price_100,price_1000,currency\n"
        "flyer,Flyer,Desc,opt,Label,nope,210,2,coated,cmyk,100,200,300,EUR\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="width_mm must be numeric"):
        load_catalog(path)


def test_catalog_rejects_zero_pages(tmp_path: Path) -> None:
    path = tmp_path / "products.csv"
    path.write_text(
        "product_id,product_title,description,option_id,option_label,width_mm,height_mm,pages,media,color,price_1,price_100,price_1000,currency\n"
        "flyer,Flyer,Desc,opt,Label,148,210,0,coated,cmyk,100,200,300,EUR\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="pages must be > 0"):
        load_catalog(path)


def test_catalog_rejects_duplicate_option_and_inconsistent_metadata(tmp_path: Path) -> None:
    dup = tmp_path / "dup.csv"
    dup.write_text(
        "product_id,product_title,description,option_id,option_label,width_mm,height_mm,pages,media,color,price_1,price_100,price_1000,currency\n"
        "flyer,Flyer,Desc,opt,Label,148,210,2,coated,cmyk,100,200,300,EUR\n"
        "flyer,Flyer,Desc,opt,Label2,148,210,2,coated,cmyk,110,210,310,EUR\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="duplicate option_id"):
        load_catalog(dup)

    inconsistent_title = tmp_path / "bad_title.csv"
    inconsistent_title.write_text(
        "product_id,product_title,description,option_id,option_label,width_mm,height_mm,pages,media,color,price_1,price_100,price_1000,currency\n"
        "flyer,Flyer,Desc,opt1,Label,148,210,2,coated,cmyk,100,200,300,EUR\n"
        "flyer,FlyerX,Desc,opt2,Label,148,210,2,coated,cmyk,110,210,310,EUR\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="inconsistent product_title"):
        load_catalog(inconsistent_title)

    inconsistent_desc = tmp_path / "bad_desc.csv"
    inconsistent_desc.write_text(
        "product_id,product_title,description,option_id,option_label,width_mm,height_mm,pages,media,color,price_1,price_100,price_1000,currency\n"
        "flyer,Flyer,Desc1,opt1,Label,148,210,2,coated,cmyk,100,200,300,EUR\n"
        "flyer,Flyer,Desc2,opt2,Label,148,210,2,coated,cmyk,110,210,310,EUR\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="inconsistent description"):
        load_catalog(inconsistent_desc)


def test_catalog_rejects_empty_data_rows(tmp_path: Path) -> None:
    path = tmp_path / "empty.csv"
    path.write_text(
        "product_id,product_title,description,option_id,option_label,width_mm,height_mm,pages,media,color,price_1,price_100,price_1000,currency\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="must contain at least one product row"):
        load_catalog(path)


def test_catalog_rejects_negative_int_field(tmp_path: Path) -> None:
    path = tmp_path / "products.csv"
    path.write_text(
        "product_id,product_title,description,option_id,option_label,width_mm,height_mm,pages,media,color,price_1,price_100,price_1000,currency\n"
        "flyer,Flyer,Desc,opt,Label,148,210,2,coated,cmyk,-1,200,300,EUR\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="price_1 must be >= 0"):
        load_catalog(path)


def test_catalog_rejects_non_positive_float(tmp_path: Path) -> None:
    path = tmp_path / "products.csv"
    path.write_text(
        "product_id,product_title,description,option_id,option_label,width_mm,height_mm,pages,media,color,price_1,price_100,price_1000,currency\n"
        "flyer,Flyer,Desc,opt,Label,0,210,2,coated,cmyk,1,200,300,EUR\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="width_mm must be > 0"):
        load_catalog(path)
