from uuid import UUID

import asyncpg

from app.domain.money import Money
from app.domain.types import CouponErrorKind, CouponInput, LineItem
from app.exceptions import DomainError, NotFoundError, ValidationError
from app.repositories import cart_repo, product_repo
from app.schemas.cart import CartItemResponse, CartResponse
from app.services.pricing import calculate_cart_total


async def get_cart_response(pool: asyncpg.Pool, user_id: UUID) -> CartResponse:
    async with pool.acquire() as conn:
        cart = await cart_repo.find_by_user(conn, user_id)
        if not cart:
            return _empty_cart_response()
        return await _build_full_response(conn, cart)


async def add_item(
    pool: asyncpg.Pool, user_id: UUID, product_id: UUID, quantity: int,
) -> CartResponse:
    async with pool.acquire() as conn:
        async with conn.transaction():
            product = await product_repo.find_by_id(conn, product_id)
            if not product:
                raise NotFoundError("Product not found", code="PRODUCT_NOT_FOUND")

            cart = await _get_or_create_locked_cart(conn, user_id)
            await cart_repo.upsert_item(conn, cart["id"], product_id, quantity)
            return await _build_full_response(conn, cart)


async def update_item(
    pool: asyncpg.Pool, user_id: UUID, product_id: UUID, quantity: int,
) -> CartResponse:
    async with pool.acquire() as conn:
        async with conn.transaction():
            cart = await cart_repo.find_by_user(conn, user_id, for_update=True)
            if not cart:
                raise NotFoundError("Cart not found", code="CART_NOT_FOUND")

            if quantity == 0:
                deleted = await cart_repo.remove_item(conn, cart["id"], product_id)
                if not deleted:
                    raise NotFoundError(
                        "Item not in cart", code="ITEM_NOT_FOUND",
                    )
            else:
                updated = await cart_repo.set_item_quantity(
                    conn, cart["id"], product_id, quantity,
                )
                if not updated:
                    raise NotFoundError(
                        "Item not in cart", code="ITEM_NOT_FOUND",
                    )

            return await _build_full_response(conn, cart)


async def remove_item(
    pool: asyncpg.Pool, user_id: UUID, product_id: UUID,
) -> CartResponse:
    async with pool.acquire() as conn:
        async with conn.transaction():
            cart = await cart_repo.find_by_user(conn, user_id, for_update=True)
            if not cart:
                raise NotFoundError("Cart not found", code="CART_NOT_FOUND")

            deleted = await cart_repo.remove_item(conn, cart["id"], product_id)
            if not deleted:
                raise NotFoundError("Item not in cart", code="ITEM_NOT_FOUND")

            return await _build_full_response(conn, cart)


async def apply_coupon(
    pool: asyncpg.Pool, user_id: UUID, code: str,
) -> CartResponse:
    async with pool.acquire() as conn:
        async with conn.transaction():
            coupon = await cart_repo.find_coupon_by_code(conn, code)
            if not coupon:
                raise NotFoundError("Coupon not found", code="COUPON_NOT_FOUND")

            cart = await _get_or_create_locked_cart(conn, user_id)

            # Single source of truth: the pricing engine owns coupon validity, so a new
            # rule lives in exactly one place and apply-time / read-time can't diverge.
            # The cart row is locked above, so the subtotal we validate is the subtotal
            # we persist against (no add/remove can slip in between check and set).
            rows = await cart_repo.find_items_with_products(conn, cart["id"])
            coupon_input = _coupon_record_to_input(coupon)
            result = calculate_cart_total(_rows_to_line_items(rows), coupon_input)
            if result.coupon_error is not None:
                raise _coupon_error_to_exception(result.coupon_error, coupon_input)

            await cart_repo.set_coupon(conn, cart["id"], coupon["id"])
            return await _build_full_response(
                conn, cart, rows=rows, coupon_id_override=coupon["id"],
            )


async def remove_coupon(pool: asyncpg.Pool, user_id: UUID) -> CartResponse:
    async with pool.acquire() as conn:
        async with conn.transaction():
            cart = await cart_repo.find_by_user(conn, user_id, for_update=True)
            if not cart:
                raise NotFoundError("Cart not found", code="CART_NOT_FOUND")

            await cart_repo.clear_coupon(conn, cart["id"])
            return await _build_full_response(conn, cart, coupon_id_override=None)


async def _get_or_create_locked_cart(
    conn: asyncpg.Connection, user_id: UUID,
) -> asyncpg.Record:
    """Return the user's cart with a row-level lock held for the transaction.

    Locking serialises concurrent mutations of the same cart (add / update / remove /
    coupon) so multi-step read-modify-write stays consistent. An existing row is taken
    FOR UPDATE; a freshly created row is already write-locked by the INSERT itself.
    """
    cart = await cart_repo.find_by_user(conn, user_id, for_update=True)
    if cart:
        return cart
    return await cart_repo.create(conn, user_id)


def _empty_cart_response() -> CartResponse:
    z = Money.ZERO
    return CartResponse(
        items=[],
        coupon_code=None,
        subtotal_paisa=0,
        subtotal_display=z.to_display(),
        discount_paisa=0,
        discount_display=z.to_display(),
        total_paisa=0,
        total_display=z.to_display(),
        coupon_applied=False,
        coupon_error=None,
    )


_UNSET = object()


def _rows_to_line_items(rows: list[asyncpg.Record]) -> list[LineItem]:
    return [
        LineItem(
            product_id=r["product_id"],
            product_name=r["product_name"],
            unit_price=Money(r["price_paisa"]),
            quantity=r["quantity"],
        )
        for r in rows
    ]


def _coupon_record_to_input(coupon: asyncpg.Record) -> CouponInput:
    return CouponInput(
        discount_type=coupon["discount_type"],
        discount_value=coupon["discount_value"],
        is_active=coupon["is_active"],
        expires_at=coupon["expires_at"],
        min_cart_total_paisa=coupon["min_cart_total_paisa"],
        max_discount_paisa=coupon["max_discount_paisa"],
    )


def _coupon_error_to_exception(
    kind: CouponErrorKind, coupon: CouponInput,
) -> DomainError:
    """Translate a pricing-engine CouponErrorKind into an HTTP-facing domain error.

    Keeps the pricing/domain layer transport-agnostic while giving apply-time callers
    a hard failure with a stable, machine-readable code.
    """
    if kind is CouponErrorKind.INACTIVE:
        return ValidationError("Coupon is inactive", code="COUPON_INACTIVE")
    if kind is CouponErrorKind.EXPIRED:
        return ValidationError("Coupon has expired", code="COUPON_EXPIRED")
    if kind is CouponErrorKind.MIN_TOTAL_NOT_MET:
        min_money = Money(coupon.min_cart_total_paisa or 0)
        return ValidationError(
            f"Cart total below minimum {min_money.to_display()}",
            code="MIN_TOTAL_NOT_MET",
        )
    return ValidationError("Coupon cannot be applied", code="COUPON_INVALID")


async def _build_full_response(
    conn: asyncpg.Connection,
    cart: asyncpg.Record,
    *,
    rows: list[asyncpg.Record] | None = None,
    coupon_id_override: UUID | None | object = _UNSET,
) -> CartResponse:
    if rows is None:
        rows = await cart_repo.find_items_with_products(conn, cart["id"])
    line_items = _rows_to_line_items(rows)

    response_items = [
        CartItemResponse(
            product_id=str(li.product_id),
            product_name=li.product_name,
            unit_price_paisa=li.unit_price.paisa,
            unit_price_display=li.unit_price.to_display(),
            quantity=li.quantity,
            line_total_paisa=li.line_total.paisa,
            line_total_display=li.line_total.to_display(),
        )
        for li in line_items
    ]

    coupon_id = cart["coupon_id"] if coupon_id_override is _UNSET else coupon_id_override
    coupon_input = None
    coupon_code = None
    if coupon_id:
        coupon = await cart_repo.find_coupon_by_id(conn, coupon_id)
        if coupon:
            coupon_code = coupon["code"]
            coupon_input = _coupon_record_to_input(coupon)

    result = calculate_cart_total(line_items, coupon_input)

    return CartResponse(
        items=response_items,
        coupon_code=coupon_code,
        subtotal_paisa=result.subtotal.paisa,
        subtotal_display=result.subtotal.to_display(),
        discount_paisa=result.discount.paisa,
        discount_display=result.discount.to_display(),
        total_paisa=result.total.paisa,
        total_display=result.total.to_display(),
        coupon_applied=result.coupon_applied,
        coupon_error=result.coupon_error.value if result.coupon_error else None,
    )
