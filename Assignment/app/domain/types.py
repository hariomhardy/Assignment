from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from uuid import UUID

from app.domain.money import Money


@dataclass(frozen=True)
class CurrentUser:
    id: UUID
    email: str


@dataclass(frozen=True)
class CouponInput:
    discount_type: str
    discount_value: int
    is_active: bool
    expires_at: datetime | None
    min_cart_total_paisa: int | None
    max_discount_paisa: int | None


@dataclass(frozen=True)
class LineItem:
    product_id: UUID
    product_name: str
    unit_price: Money
    quantity: int

    @property
    def line_total(self) -> Money:
        return self.unit_price.multiply(self.quantity)


class CouponErrorKind(str, Enum):
    NOT_FOUND = "not_found"
    INACTIVE = "inactive"
    EXPIRED = "expired"
    MIN_TOTAL_NOT_MET = "min_total_not_met"


@dataclass(frozen=True)
class PricingResult:
    subtotal: Money
    discount: Money
    total: Money
    coupon_applied: bool
    coupon_error: CouponErrorKind | None
