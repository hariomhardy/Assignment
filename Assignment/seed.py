import asyncio

import asyncpg
import bcrypt

from app.config import settings

PRODUCTS = [
    ("Wireless Mouse", "Ergonomic wireless mouse with USB receiver", 49900),
    ("USB-C Hub", "7-in-1 USB-C hub with HDMI and ethernet", 129900),
    ("Mechanical Keyboard", "Full-size keyboard with Cherry MX Blue switches", 299900),
    ("Monitor Stand", "Adjustable aluminium monitor stand", 149900),
    ("Webcam HD", "1080p HD webcam with built-in microphone", 499900),
    ("Desk Lamp", "LED desk lamp with adjustable brightness", 24900),
]

COUPONS = [
    ("SAVE10", "percentage", 10, True, None, None, None),
    ("FLAT500", "flat", 50000, True, None, 100000, None),
    ("MEGA50", "percentage", 50, True, None, None, 75000),
]

USERS = [
    ("alice@test.com", "password123"),
    ("bob@test.com", "password123"),
]


async def seed():
    pool = await asyncpg.create_pool(dsn=settings.DATABASE_URL, min_size=1, max_size=3)

    async with pool.acquire() as conn:
        for email, password in USERS:
            await conn.execute(
                """
                INSERT INTO users (email, password_hash)
                VALUES ($1, $2)
                ON CONFLICT (email) DO NOTHING
                """,
                email,
                bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode(),
            )

        existing = await conn.fetchval("SELECT count(*) FROM products")
        if existing == 0:
            for name, desc, price in PRODUCTS:
                await conn.execute(
                    "INSERT INTO products (name, description, price_paisa) VALUES ($1, $2, $3)",
                    name,
                    desc,
                    price,
                )

        for code, dtype, dval, active, expires, min_total, max_disc in COUPONS:
            await conn.execute(
                """
                INSERT INTO coupons (code, discount_type, discount_value, is_active,
                                     expires_at, min_cart_total_paisa, max_discount_paisa)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                ON CONFLICT (code) DO NOTHING
                """,
                code,
                dtype,
                dval,
                active,
                expires,
                min_total,
                max_disc,
            )

    await pool.close()
    print("Seeded: 2 users, 6 products, 3 coupons")


if __name__ == "__main__":
    asyncio.run(seed())
