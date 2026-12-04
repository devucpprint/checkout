from __future__ import annotations

import pytest

from app.pricing import PricingError, quote_job_total


@pytest.mark.parametrize(
    ("copies", "expected"),
    [
        (1, 100),
        (100, 200),
        (1000, 300),
        (3000, 900),
    ],
)
def test_pricing_allowed_quantities(copies: int, expected: int) -> None:
    result = quote_job_total(100, 200, 300, copies)
    assert result.total_minor == expected


def test_pricing_rejects_50_copies() -> None:
    with pytest.raises(PricingError):
        quote_job_total(100, 200, 300, 50)


def test_pricing_rejects_1500_copies() -> None:
    with pytest.raises(PricingError):
        quote_job_total(100, 200, 300, 1500)