from uuid import UUID

import asyncpg


async def find_by_user(
    conn: asyncpg.Connection, user_id: UUID, *, for_update: bool = False,
) -> asyncpg.Record | None:
    # FOR UPDATE takes a row-level lock so concurrent mutations of the same cart
    # serialise within their transactions. The caller must already be inside a
    # transaction for the lock to be held until commit. The suffix is a fixed
    # literal (no interpolation of user input), so this stays injection-safe.
    suffix = " FOR UPDATE" if for_update else ""
    return await conn.fetchrow(
        f"SELECT * FROM carts WHERE user_id = $1{suffix}", user_id,
    )


async def create(conn: asyncpg.Connection, user_id: UUID) -> asyncpg.Record:
    return await conn.fetchrow(
        """
        INSERT INTO carts (user_id) VALUES ($1)
        ON CONFLICT (user_id) DO UPDATE SET updated_at = now()
        RETURNING *
        """,
        user_id,
    )


async def find_items_with_products(
    conn: asyncpg.Connection, cart_id: UUID,
) -> list[asyncpg.Record]:
    return await conn.fetch(
        """
        SELECT ci.id, ci.product_id, ci.quantity, ci.created_at, ci.updated_at,
               p.name AS product_name, p.price_paisa, p.is_active
        FROM cart_items ci
        JOIN products p ON p.id = ci.product_id
        WHERE ci.cart_id = $1
        ORDER BY ci.created_at
        """,
        cart_id,
    )


async def upsert_item(
    conn: asyncpg.Connection, cart_id: UUID, product_id: UUID, qty: int,
) -> asyncpg.Record:
    return await conn.fetchrow(
        """
        INSERT INTO cart_items (cart_id, product_id, quantity)
        VALUES ($1, $2, $3)
        ON CONFLICT (cart_id, product_id)
        DO UPDATE SET quantity = cart_items.quantity + EXCLUDED.quantity,
                      updated_at = now()
        RETURNING id, cart_id, product_id, quantity, updated_at
        """,
        cart_id,
        product_id,
        qty,
    )


async def set_item_quantity(
    conn: asyncpg.Connection, cart_id: UUID, product_id: UUID, qty: int,
) -> asyncpg.Record | None:
    return await conn.fetchrow(
        """
        UPDATE cart_items
        SET quantity = $3, updated_at = now()
        WHERE cart_id = $1 AND product_id = $2
        RETURNING id, cart_id, product_id, quantity, updated_at
        """,
        cart_id,
        product_id,
        qty,
    )


async def remove_item(
    conn: asyncpg.Connection, cart_id: UUID, product_id: UUID,
) -> asyncpg.Record | None:
    return await conn.fetchrow(
        """
        DELETE FROM cart_items
        WHERE cart_id = $1 AND product_id = $2
        RETURNING id
        """,
        cart_id,
        product_id,
    )


async def set_coupon(
    conn: asyncpg.Connection, cart_id: UUID, coupon_id: UUID,
) -> None:
    await conn.execute(
        "UPDATE carts SET coupon_id = $2, updated_at = now() WHERE id = $1",
        cart_id,
        coupon_id,
    )


async def clear_coupon(conn: asyncpg.Connection, cart_id: UUID) -> None:
    await conn.execute(
        "UPDATE carts SET coupon_id = NULL, updated_at = now() WHERE id = $1",
        cart_id,
    )


async def find_coupon_by_code(
    conn: asyncpg.Connection, code: str,
) -> asyncpg.Record | None:
    return await conn.fetchrow("SELECT * FROM coupons WHERE code = $1", code)


async def find_coupon_by_id(
    conn: asyncpg.Connection, coupon_id: UUID,
) -> asyncpg.Record | None:
    return await conn.fetchrow("SELECT * FROM coupons WHERE id = $1", coupon_id)
