from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class AddItemRequest(BaseModel):
    product_id: UUID
    quantity: int = Field(gt=0, le=999)


class UpdateItemRequest(BaseModel):
    quantity: int = Field(ge=0, le=999)


class ApplyCouponRequest(BaseModel):
    code: str = Field(..., min_length=1, max_length=50)

    @field_validator("code", mode="before")
    @classmethod
    def _normalize_code(cls, value: object) -> object:
        # Codes are stored/seeded uppercase; normalise input so "save10" matches
        # "SAVE10" and surrounding whitespace never causes a spurious miss. Runs
        # before length checks, so a whitespace-only code is rejected as empty.
        if isinstance(value, str):
            return value.strip().upper()
        return value


class CartItemResponse(BaseModel):
    product_id: str
    product_name: str
    unit_price_paisa: int
    unit_price_display: str
    quantity: int
    line_total_paisa: int
    line_total_display: str


class CartResponse(BaseModel):
    items: list[CartItemResponse]
    coupon_code: str | None = None
    subtotal_paisa: int
    subtotal_display: str
    discount_paisa: int
    discount_display: str
    total_paisa: int
    total_display: str
    coupon_applied: bool
    coupon_error: str | None = None
