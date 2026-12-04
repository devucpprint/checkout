from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PricingResult:
    total_minor: int
    include_unit_price: bool


class PricingError(ValueError):
    pass


def quote_job_total(price_1: int, price_100: int, price_1000: int, copies: int) -> PricingResult:
    if copies == 1:
        return PricingResult(total_minor=price_1, include_unit_price=False)
    if copies == 100:
        return PricingResult(total_minor=price_100, include_unit_price=False)
    if copies == 1000:
        return PricingResult(total_minor=price_1000, include_unit_price=True)
    if copies > 1000 and copies % 1000 == 0:
        return PricingResult(total_minor=(copies // 1000) * price_1000, include_unit_price=True)
    raise PricingError("Allowed copies are 1, 100, 1000, or integer multiples of 1000")