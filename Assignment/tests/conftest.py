from pathlib import Path

import asyncpg
import pytest
from httpx import ASGITransport, AsyncClient

from app.config import settings
import app.database as db_module
from app.main import app


@pytest.fixture(scope="session")
async def test_pool():
    try:
        sys_conn = await asyncpg.connect(dsn=settings.DATABASE_URL)
        try:
            await sys_conn.execute("CREATE DATABASE cart_db_test OWNER cart_user")
        except asyncpg.DuplicateDatabaseError:
            pass
        finally:
            await sys_conn.close()
    except Exception:
        pass

    pool = await asyncpg.create_pool(
        dsn=settings.TEST_DATABASE_URL,
        min_size=2,
        # Headroom above the fan-out used by the concurrency tests so that
        # genuinely-parallel requests aren't serialised by connection scarcity.
        max_size=12,
    )
    sql = (Path(__file__).resolve().parent.parent / "schema.sql").read_text()
    async with pool.acquire() as conn:
        await conn.execute(sql)

    yield pool
    await pool.close()


@pytest.fixture(autouse=True)
async def setup_and_cleanup(test_pool):
    db_module.pool = test_pool
    yield
    async with test_pool.acquire() as conn:
        await conn.execute("DELETE FROM cart_items")
        await conn.execute("DELETE FROM carts")
        await conn.execute("DELETE FROM products")
        await conn.execute("DELETE FROM coupons")
        await conn.execute("DELETE FROM users")


@pytest.fixture
async def client():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c


@pytest.fixture
def auth_headers(client):
    async def _get_headers(email="alice@test.com", password="password123"):
        await client.post(
            "/api/v1/auth/signup",
            json={"email": email, "password": password},
        )
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        token = resp.json()["access_token"]
        return {"Authorization": f"Bearer {token}"}

    return _get_headers


@pytest.fixture
async def seed_products(test_pool):
    products = [
        ("Wireless Mouse", "Ergonomic wireless mouse", 49900),
        ("USB-C Hub", "7-in-1 USB-C hub", 129900),
        ("Mechanical Keyboard", "Cherry MX Blue switches", 299900),
        ("Monitor Stand", "Adjustable monitor stand", 149900),
        ("Webcam HD", "1080p HD webcam", 499900),
        ("Desk Lamp", "LED desk lamp", 24900),
    ]
    ids = []
    async with test_pool.acquire() as conn:
        for name, desc, price in products:
            row = await conn.fetchrow(
                "INSERT INTO products (name, description, price_paisa) VALUES ($1, $2, $3) RETURNING id",
                name,
                desc,
                price,
            )
            ids.append(row["id"])
    return ids


@pytest.fixture
async def seed_coupons(test_pool):
    coupons = {
        "SAVE10": ("percentage", 10, True, None, None, None),
        "FLAT500": ("flat", 50000, True, None, 100000, None),
        "MEGA50": ("percentage", 50, True, None, None, 75000),
    }
    result = {}
    async with test_pool.acquire() as conn:
        for code, (dtype, dval, active, expires, min_total, max_disc) in coupons.items():
            row = await conn.fetchrow(
                """
                INSERT INTO coupons (code, discount_type, discount_value, is_active,
                                     expires_at, min_cart_total_paisa, max_discount_paisa)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                RETURNING id
                """,
                code,
                dtype,
                dval,
                active,
                expires,
                min_total,
                max_disc,
            )
            result[code] = row["id"]
    return result
