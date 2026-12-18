# checkout
A minimalistic print extension for the Universal Commerce Protocol (UCP), designed to enable print-specific transactions while remaining as small and compatible as possible.

Print request/response example pairs:

- `catalog_search_request.json` / `catalog_search_response.json`
- `catalog_lookup_request.json` / `catalog_lookup_response.json`
- `cart_request.json` / `cart_response.json`
- `checkout_request.json` / `checkout_response.json`
- `business_card_checkout_request.json` / `business_card_checkout_response.json`
- `order_request.json` / `order_response.json`
- `order_rejected_direct_response.json` - Direct rejection response when preflight fails before supplier acceptance.
- `order_rejected_belated_cancellation_response.json` - Belated cancellation response after supplier acceptance when preflight later fails.

Validate print example payloads:

`python scripts/test_print_examples.py`
