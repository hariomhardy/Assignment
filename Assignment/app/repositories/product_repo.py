from uuid import UUID

import asyncpg


async def list_active(
    conn: asyncpg.Connection, skip: int = 0, limit: int = 20,
) -> list[asyncpg.Record]:
    return await conn.fetch(
        """
        SELECT id, name, description, price_paisa
        FROM products
        WHERE is_active = true
        ORDER BY created_at
        LIMIT $1 OFFSET $2
        """,
        limit,
        skip,
    )


async def count_active(conn: asyncpg.Connection) -> int:
    return await conn.fetchval(
        "SELECT count(*) FROM products WHERE is_active = true",
    )


async def find_by_id(conn: asyncpg.Connection, product_id: UUID) -> asyncpg.Record | None:
    return await conn.fetchrow(
        """
        SELECT id, name, description, price_paisa, is_active
        FROM products
        WHERE id = $1 AND is_active = true
        """,
        product_id,
    )
