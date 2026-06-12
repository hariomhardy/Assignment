from pathlib import Path

import asyncpg

from app.config import settings

pool: asyncpg.Pool | None = None

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "schema.sql"


async def create_pool() -> asyncpg.Pool:
    global pool
    pool = await asyncpg.create_pool(
        dsn=settings.DATABASE_URL,
        min_size=5,
        max_size=20,
        max_inactive_connection_lifetime=3600,
        command_timeout=10,
    )
    return pool


async def close_pool() -> None:
    global pool
    if pool:
        await pool.close()
        pool = None


def get_pool() -> asyncpg.Pool:
    if pool is None:
        raise RuntimeError("Database pool not initialised — call create_pool() first")
    return pool


async def init_schema() -> None:
    """Apply schema.sql against the current pool."""
    sql = SCHEMA_PATH.read_text()
    async with get_pool().acquire() as conn:
        await conn.execute(sql)
