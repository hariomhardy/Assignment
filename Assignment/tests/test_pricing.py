from datetime import UTC, datetime, timedelta

from app.domain.money import Money
from app.domain.types import CouponErrorKind, CouponInput, LineItem, PricingResult
from app.services.pricing import (
    FlatDiscount,
    PercentageDiscount,
    calculate_cart_total,
)


def _item(name: str = "Widget", price_paisa: int = 10000, qty: int = 1) -> LineItem:
    from uuid import uuid4

    return LineItem(
        product_id=uuid4(),
        product_name=name,
        unit_price=Money(price_paisa),
        quantity=qty,
    )


def _coupon(
    discount_type: str = "percentage",
    discount_value: int = 10,
    is_active: bool = True,
    expires_at: datetime | None = None,
    min_cart_total_paisa: int | None = None,
    max_discount_paisa: int | None = None,
) -> CouponInput:
    return CouponInput(
        discount_type=discount_type,
        discount_value=discount_value,
        is_active=is_active,
        expires_at=expires_at,
        min_cart_total_paisa=min_cart_total_paisa,
        max_discount_paisa=max_discount_paisa,
    )


class TestPercentageDiscount:
    def test_basic(self):
        strategy = PercentageDiscount(10)
        result = strategy.calculate(Money(10000), [])
        assert result == Money(1000)

    def test_rounding_truncates(self):
        strategy = PercentageDiscount(10)
        result = strategy.calculate(Money(999), [])
        assert result == Money(99)

    def test_with_cap(self):
        strategy = PercentageDiscount(50, max_discount=Money(2000))
        result = strategy.calculate(Money(10000), [])
        assert result == Money(2000)

    def test_cap_not_reached(self):
        strategy = PercentageDiscount(10, max_discount=Money(5000))
        result = strategy.calculate(Money(10000), [])
        assert result == Money(1000)


class TestFlatDiscount:
    def test_basic(self):
        strategy = FlatDiscount(Money(5000))
        result = strategy.calculate(Money(10000), [])
        assert result == Money(5000)

    def test_exceeds_subtotal_capped(self):
        strategy = FlatDiscount(Money(15000))
        result = strategy.calculate(Money(10000), [])
        assert result == Money(10000)


class TestCalculateCartTotal:
    def test_empty_cart(self):
        result = calculate_cart_total([])
        assert result.subtotal == Money.ZERO
        assert result.discount == Money.ZERO
        assert result.total == Money.ZERO
        assert result.coupon_applied is False
        assert result.coupon_error is None

    def test_single_item(self):
        items = [_item(price_paisa=50000, qty=2)]
        result = calculate_cart_total(items)
        assert result.subtotal == Money(100000)
        assert result.total == Money(100000)

    def test_multiple_items(self):
        items = [
            _item("A", price_paisa=10000, qty=1),
            _item("B", price_paisa=20000, qty=3),
        ]
        result = calculate_cart_total(items)
        assert result.subtotal == Money(70000)

    def test_percentage_coupon(self):
        items = [_item(price_paisa=100000, qty=1)]
        coupon = _coupon(discount_type="percentage", discount_value=10)
        result = calculate_cart_total(items, coupon)
        assert result.subtotal == Money(100000)
        assert result.discount == Money(10000)
        assert result.total == Money(90000)
        assert result.coupon_applied is True
        assert result.coupon_error is None

    def test_flat_coupon(self):
        items = [_item(price_paisa=100000, qty=1)]
        coupon = _coupon(discount_type="flat", discount_value=25000)
        result = calculate_cart_total(items, coupon)
        assert result.discount == Money(25000)
        assert result.total == Money(75000)
        assert result.coupon_applied is True

    def test_inactive_coupon(self):
        items = [_item(price_paisa=10000, qty=1)]
        coupon = _coupon(is_active=False)
        result = calculate_cart_total(items, coupon)
        assert result.coupon_applied is False
        assert result.coupon_error is CouponErrorKind.INACTIVE

    def test_expired_coupon(self):
        items = [_item(price_paisa=10000, qty=1)]
        past = datetime.now(UTC) - timedelta(days=1)
        coupon = _coupon(expires_at=past)
        result = calculate_cart_total(items, coupon, now=datetime.now(UTC))
        assert result.coupon_applied is False
        assert result.coupon_error is CouponErrorKind.EXPIRED

    def test_min_total_not_met(self):
        items = [_item(price_paisa=5000, qty=1)]
        coupon = _coupon(min_cart_total_paisa=10000)
        result = calculate_cart_total(items, coupon)
        assert result.coupon_applied is False
        assert result.coupon_error is CouponErrorKind.MIN_TOTAL_NOT_MET

    def test_hundred_percent_off(self):
        items = [_item(price_paisa=10000, qty=1)]
        coupon = _coupon(discount_type="percentage", discount_value=100)
        result = calculate_cart_total(items, coupon)
        assert result.discount == Money(10000)
        assert result.total == Money.ZERO

    def test_flat_exceeds_subtotal(self):
        items = [_item(price_paisa=5000, qty=1)]
        coupon = _coupon(discount_type="flat", discount_value=10000)
        result = calculate_cart_total(items, coupon)
        assert result.discount == Money(5000)
        assert result.total == Money.ZERO

    def test_coupon_error_is_enum_not_string(self):
        items = [_item(price_paisa=10000, qty=1)]
        coupon = _coupon(is_active=False)
        result = calculate_cart_total(items, coupon)
        assert isinstance(result.coupon_error, CouponErrorKind)

    def test_result_is_pricing_result(self):
        result = calculate_cart_total([])
        assert isinstance(result, PricingResult)

    def test_percentage_with_cap(self):
        items = [_item(price_paisa=200000, qty=1)]
        coupon = _coupon(
            discount_type="percentage",
            discount_value=50,
            max_discount_paisa=75000,
        )
        result = calculate_cart_total(items, coupon)
        assert result.discount == Money(75000)
        assert result.total == Money(125000)
