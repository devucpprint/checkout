from copy import deepcopy


MIXED_PRODUCT_TYPES = (
    "adhesive_bound_book",
    "saddle_stitched_book",
    "business_cards",
    "flyers",
    "stickers",
    "posters",
    "brochures",
    "labels",
    "postcards",
    "notebooks",
)

MIXED_PRODUCT_NAMES = {
    "adhesive_bound_book": "Perfect-Bound / Adhesive-Bound Book",
    "saddle_stitched_book": "Saddle-Stitched Book",
    "business_cards": "Business Cards",
    "flyers": "Flyers",
    "stickers": "Stickers",
    "posters": "Posters",
    "brochures": "Brochures",
    "labels": "Labels",
    "postcards": "Postcards",
    "notebooks": "Notebooks",
}

MEDIA_OPTIONS = ("Silk", "Uncoated", "Gloss", "Recycled")
COLOR_OPTIONS = ("White", "Black", "Natural", "Blue")
FINISH_OPTIONS = ("Matte", "Gloss", "Soft-touch", "Uncoated")


def mixed_product_ids(store, count=120):
    return [f"{store}-mixed-product-{number:03d}" for number in range(1, count + 1)]


def build_mixed_catalog(store, intent_format, schema, count=120):
    """Build a deterministic catalog with 120 products and synthetic variants."""
    products = []
    product_ids = mixed_product_ids(store, count)

    for index, product_id in enumerate(product_ids, start=1):
        type_index = (index - 1) // 12
        product_type = MIXED_PRODUCT_TYPES[type_index]
        edition = ((index - 1) % 12) + 1
        media = MEDIA_OPTIONS[(index - 1) % len(MEDIA_OPTIONS)]
        color = COLOR_OPTIONS[(edition - 1) % len(COLOR_OPTIONS)]
        finish = FINISH_OPTIONS[(edition - 1) % len(FINISH_OPTIONS)]

        print_product = {
            "product_type": product_type,
            "size": "A5" if product_type in {"flyers", "brochures", "postcards"} else "A4",
            "media": media,
            "color": color,
            "finish": finish,
        }

        if product_type in {"adhesive_bound_book", "saddle_stitched_book"}:
            print_product.update({
                "binding": "adhesive_bound" if product_type == "adhesive_bound_book" else "saddle_stitched",
                "pages": 48 if edition % 2 == 0 else 24,
                "interior_media": MEDIA_OPTIONS[edition % len(MEDIA_OPTIONS)],
                "cover_media": media,
                "cover_color": color,
                "cover_finish": finish,
            })
        elif product_type == "stickers":
            print_product.update({
                "shape": ("circle", "square", "die-cut")[edition % 3],
                "adhesive": "permanent" if edition % 2 else "removable",
            })
        elif product_type == "labels":
            print_product["shape"] = "rectangle"

        title = f"{MIXED_PRODUCT_NAMES[product_type]} {edition:02d}"
        description = f"{title} with {media} media, {color} color, and {finish} finish."
        product_description = {
            "schema": schema,
            "print_product": deepcopy(print_product),
        }

        variants = []
        for variant_number in range(1, 4):
            variant_media = MEDIA_OPTIONS[(index + variant_number - 2) % len(MEDIA_OPTIONS)]
            variant_color = COLOR_OPTIONS[(edition + variant_number - 1) % len(COLOR_OPTIONS)]
            variant_finish = FINISH_OPTIONS[(edition + variant_number - 1) % len(FINISH_OPTIONS)]
            variant_print_product = deepcopy(print_product)
            variant_print_product.update({
                "media": variant_media,
                "color": variant_color,
                "finish": variant_finish,
            })
            if product_type in {"adhesive_bound_book", "saddle_stitched_book"}:
                variant_print_product["interior_media"] = variant_media
                variant_print_product["cover_media"] = MEDIA_OPTIONS[(index + variant_number) % len(MEDIA_OPTIONS)]
                variant_print_product["cover_color"] = COLOR_OPTIONS[(edition + variant_number) % len(COLOR_OPTIONS)]
                variant_print_product["cover_finish"] = FINISH_OPTIONS[(edition + variant_number) % len(FINISH_OPTIONS)]

            variant_description = {
                "schema": schema,
                "print_product": deepcopy(variant_print_product),
            }
            variant_id = f"{product_id}-variant-{variant_number}"
            item_id = f"{product_id}-item-{variant_number}"
            variants.append({
                "id": variant_id,
                "sku": f"{store.upper()}-{index:03d}-{variant_number}",
                "name": f"{title} - {variant_media} / {variant_color} / {variant_finish}",
                "unit_price": round(8.0 + index * 0.25 + variant_number * 2.0, 2),
                "quantity_unit": {
                    "unit": "C62",
                    "scale": 0,
                    "display_text": "items",
                    "increment": 25 if product_type in {"stickers", "labels", "business_cards"} else 10,
                },
                "print_description": deepcopy(variant_description),
                "items": [{
                    "id": item_id,
                    "name": f"{title} item {variant_number}",
                    "print_description": deepcopy(variant_description),
                }],
            })

        products.append({
            "id": product_id,
            "name": title,
            "description": description,
            "intent_format": intent_format,
            "print_description": deepcopy(product_description),
            "variants": variants,
        })

    return products
