import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.domain.money import Money


class TestConstruction:
    def test_create_with_positive_paisa(self):
        m = Money(500)
        assert m.paisa == 500

    def test_create_zero(self):
        m = Money(0)
        assert m.paisa == 0

    def test_negative_raises(self):
        with pytest.raises(ValueError, match="Money cannot be negative"):
            Money(-1)

    def test_frozen(self):
        m = Money(100)
        with pytest.raises(AttributeError):
            m.paisa = 200  # type: ignore[misc]


class TestZeroConstant:
    def test_zero_is_zero(self):
        assert Money.ZERO.paisa == 0

    def test_zero_is_money(self):
        assert isinstance(Money.ZERO, Money)


class TestAdd:
    def test_basic(self):
        assert Money(100).add(Money(200)) == Money(300)

    def test_add_zero(self):
        assert Money(500).add(Money.ZERO) == Money(500)

    def test_commutative(self):
        a, b = Money(100), Money(200)
        assert a.add(b) == b.add(a)


class TestSubtract:
    def test_basic(self):
        assert Money(500).subtract(Money(200)) == Money(300)

    def test_floors_at_zero(self):
        assert Money(100).subtract(Money(500)) == Money.ZERO

    def test_exact_zero(self):
        assert Money(300).subtract(Money(300)) == Money.ZERO

    def test_subtract_zero(self):
        assert Money(500).subtract(Money.ZERO) == Money(500)


class TestMultiply:
    def test_basic(self):
        assert Money(250).multiply(3) == Money(750)

    def test_multiply_by_zero(self):
        assert Money(500).multiply(0) == Money.ZERO

    def test_multiply_by_one(self):
        assert Money(999).multiply(1) == Money(999)


class TestFraction:
    def test_ten_percent(self):
        assert Money(1000).fraction(10, 100) == Money(100)

    def test_truncates_down(self):
        # 999 * 10 / 100 = 99.9 → truncates to 99
        assert Money(999).fraction(10, 100) == Money(99)

    def test_fifty_percent(self):
        assert Money(500).fraction(50, 100) == Money(250)

    def test_one_third(self):
        # 100 * 1 / 3 = 33.33 → truncates to 33
        assert Money(100).fraction(1, 3) == Money(33)

    def test_full_amount(self):
        assert Money(1000).fraction(100, 100) == Money(1000)


class TestCap:
    def test_below_ceiling(self):
        assert Money(100).cap(Money(500)) == Money(100)

    def test_above_ceiling(self):
        assert Money(500).cap(Money(100)) == Money(100)

    def test_equal_to_ceiling(self):
        assert Money(300).cap(Money(300)) == Money(300)


class TestDisplay:
    def test_whole_rupees(self):
        assert Money(10000).to_display() == "₹100.00"

    def test_with_paisa(self):
        assert Money(9950).to_display() == "₹99.50"

    def test_single_digit_paisa(self):
        assert Money(1005).to_display() == "₹10.05"

    def test_zero(self):
        assert Money.ZERO.to_display() == "₹0.00"

    def test_one_paisa(self):
        assert Money(1).to_display() == "₹0.01"

    def test_large_amount(self):
        assert Money(499900).to_display() == "₹4999.00"


class TestEquality:
    def test_equal(self):
        assert Money(100) == Money(100)

    def test_not_equal(self):
        assert Money(100) != Money(200)


# The autouse DB-cleanup fixture is function-scoped and irrelevant to these pure-math
# properties, so we suppress Hypothesis's function_scoped_fixture health check.
_PROPERTY = settings(suppress_health_check=[HealthCheck.function_scoped_fixture])
_PAISA = st.integers(min_value=0, max_value=10**12)


class TestMoneyProperties:
    """Invariants that must hold for *any* amount, checked with Hypothesis."""

    @_PROPERTY
    @given(a=_PAISA, b=_PAISA)
    def test_subtract_never_negative(self, a, b):
        assert Money(a).subtract(Money(b)).paisa >= 0

    @_PROPERTY
    @given(a=_PAISA, b=_PAISA)
    def test_add_is_commutative(self, a, b):
        assert Money(a).add(Money(b)) == Money(b).add(Money(a))

    @_PROPERTY
    @given(a=_PAISA, b=_PAISA, c=_PAISA)
    def test_add_is_associative(self, a, b, c):
        assert Money(a).add(Money(b)).add(Money(c)) == Money(a).add(
            Money(b).add(Money(c)),
        )

    @_PROPERTY
    @given(amount=_PAISA, pct=st.integers(min_value=0, max_value=100))
    def test_percentage_fraction_never_exceeds_amount(self, amount, pct):
        # A discount of pct% (pct <= 100) can never be larger than the amount itself.
        assert Money(amount).fraction(pct, 100).paisa <= amount

    @_PROPERTY
    @given(amount=_PAISA, qty=st.integers(min_value=0, max_value=10_000))
    def test_multiply_matches_integer_math(self, amount, qty):
        assert Money(amount).multiply(qty).paisa == amount * qty

    @_PROPERTY
    @given(amount=_PAISA, ceiling=_PAISA)
    def test_cap_bounds_and_is_idempotent(self, amount, ceiling):
        capped = Money(amount).cap(Money(ceiling))
        assert capped.paisa <= ceiling
        assert capped.cap(Money(ceiling)) == capped

    @_PROPERTY
    @given(amount=_PAISA)
    def test_display_roundtrips_to_paisa(self, amount):
        rupees, paise = Money(amount).to_display().lstrip("₹").split(".")
        assert int(rupees) * 100 + int(paise) == amount

    @_PROPERTY
    @given(amount=_PAISA, discount=_PAISA)
    def test_total_after_discount_within_bounds(self, amount, discount):
        # subtotal - discount floors at zero and never exceeds the subtotal.
        total = Money(amount).subtract(Money(discount))
        assert 0 <= total.paisa <= amount
