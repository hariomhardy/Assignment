from __future__ import annotations

from datetime import UTC, datetime
from typing import Callable, Protocol

from app.domain.money import Money
from app.domain.types import CouponErrorKind, CouponInput, LineItem, PricingResult


class DiscountStrategy(Protocol):
    def calculate(self, subtotal: Money, items: list[LineItem]) -> Money: ...


class PercentageDiscount:
    def __init__(self, percentage: int, max_discount: Money | None = None):
        self.percentage = percentage
        self.max_discount = max_discount

    @classmethod
    def from_coupon(cls, coupon: CouponInput) -> PercentageDiscount:
        max_discount = Money(coupon.max_discount_paisa) if coupon.max_discount_paisa else None
        return cls(coupon.discount_value, max_discount)

    def calculate(self, subtotal: Money, items: list[LineItem]) -> Money:
        raw = subtotal.fraction(self.percentage, 100)
        if self.max_discount:
            raw = raw.cap(self.max_discount)
        return raw


class FlatDiscount:
    def __init__(self, amount: Money):
        self.amount = amount

    @classmethod
    def from_coupon(cls, coupon: CouponInput) -> FlatDiscount:
        return cls(Money(coupon.discount_value))

    def calculate(self, subtotal: Money, items: list[LineItem]) -> Money:
        return self.amount.cap(subtotal)


StrategyFactory = Callable[[CouponInput], DiscountStrategy]

STRATEGY_REGISTRY: dict[str, StrategyFactory] = {
    "percentage": PercentageDiscount.from_coupon,
    "flat": FlatDiscount.from_coupon,
}


def build_strategy(coupon: CouponInput) -> DiscountStrategy:
    factory = STRATEGY_REGISTRY.get(coupon.discount_type)
    if not factory:
        raise ValueError(f"Unknown discount type: {coupon.discount_type}")
    return factory(coupon)


def calculate_cart_total(
    items: list[LineItem],
    coupon: CouponInput | None = None,
    now: datetime | None = None,
) -> PricingResult:
    subtotal = Money.ZERO
    for item in items:
        subtotal = subtotal.add(item.line_total)

    if not coupon:
        return PricingResult(
            subtotal=subtotal,
            discount=Money.ZERO,
            total=subtotal,
            coupon_applied=False,
            coupon_error=None,
        )

    error = _validate_coupon(coupon, subtotal, now)
    if error:
        return PricingResult(
            subtotal=subtotal,
            discount=Money.ZERO,
            total=subtotal,
            coupon_applied=False,
            coupon_error=error,
        )

    strategy = build_strategy(coupon)
    discount = strategy.calculate(subtotal, items)
    total = subtotal.subtract(discount)

    return PricingResult(
        subtotal=subtotal,
        discount=discount,
        total=total,
        coupon_applied=True,
        coupon_error=None,
    )


def _validate_coupon(
    coupon: CouponInput, subtotal: Money, now: datetime | None,
) -> CouponErrorKind | None:
    if not coupon.is_active:
        return CouponErrorKind.INACTIVE
    if coupon.expires_at and (now or datetime.now(UTC)) > coupon.expires_at:
        return CouponErrorKind.EXPIRED
    if coupon.min_cart_total_paisa and subtotal.paisa < coupon.min_cart_total_paisa:
        return CouponErrorKind.MIN_TOTAL_NOT_MET
    return None
