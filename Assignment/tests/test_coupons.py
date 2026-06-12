from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient


class TestApplyCoupon:
    async def test_apply_valid_coupon(
        self, client: AsyncClient, auth_headers, seed_products, seed_coupons,
    ):
        headers = await auth_headers()
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[0]), "quantity": 1},
            headers=headers,
        )

        resp = await client.post(
            "/api/v1/cart/coupon",
            json={"code": "SAVE10"},
            headers=headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["coupon_code"] == "SAVE10"
        assert data["coupon_applied"] is True
        assert data["discount_paisa"] == 4990

    async def test_apply_nonexistent_coupon(
        self, client: AsyncClient, auth_headers, seed_products,
    ):
        headers = await auth_headers()
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[0]), "quantity": 1},
            headers=headers,
        )

        resp = await client.post(
            "/api/v1/cart/coupon",
            json={"code": "DOESNOTEXIST"},
            headers=headers,
        )
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "COUPON_NOT_FOUND"

    async def test_apply_expired_coupon(
        self, client: AsyncClient, auth_headers, seed_products, test_pool,
    ):
        headers = await auth_headers()
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[0]), "quantity": 1},
            headers=headers,
        )

        past = datetime.now(UTC) - timedelta(days=1)
        async with test_pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO coupons (code, discount_type, discount_value, is_active, expires_at)
                VALUES ($1, $2, $3, $4, $5)
                """,
                "EXPIRED10",
                "percentage",
                10,
                True,
                past,
            )

        resp = await client.post(
            "/api/v1/cart/coupon",
            json={"code": "EXPIRED10"},
            headers=headers,
        )
        assert resp.status_code == 400
        assert resp.json()["error"]["code"] == "COUPON_EXPIRED"

    async def test_apply_inactive_coupon(
        self, client: AsyncClient, auth_headers, seed_products, test_pool,
    ):
        headers = await auth_headers()
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[0]), "quantity": 1},
            headers=headers,
        )

        async with test_pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO coupons (code, discount_type, discount_value, is_active)
                VALUES ($1, $2, $3, $4)
                """,
                "INACTIVE10",
                "percentage",
                10,
                False,
            )

        resp = await client.post(
            "/api/v1/cart/coupon",
            json={"code": "INACTIVE10"},
            headers=headers,
        )
        assert resp.status_code == 400
        assert resp.json()["error"]["code"] == "COUPON_INACTIVE"

    async def test_min_total_not_met(
        self, client: AsyncClient, auth_headers, seed_products, seed_coupons,
    ):
        headers = await auth_headers()
        # Desk Lamp = ₹249 (24900 paisa), FLAT500 requires min ₹1000 (100000 paisa)
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[5]), "quantity": 1},
            headers=headers,
        )

        resp = await client.post(
            "/api/v1/cart/coupon",
            json={"code": "FLAT500"},
            headers=headers,
        )
        assert resp.status_code == 400
        assert resp.json()["error"]["code"] == "MIN_TOTAL_NOT_MET"

    async def test_replace_existing_coupon(
        self, client: AsyncClient, auth_headers, seed_products, seed_coupons,
    ):
        headers = await auth_headers()
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[2]), "quantity": 1},
            headers=headers,
        )

        await client.post(
            "/api/v1/cart/coupon",
            json={"code": "SAVE10"},
            headers=headers,
        )
        resp = await client.post(
            "/api/v1/cart/coupon",
            json={"code": "MEGA50"},
            headers=headers,
        )
        assert resp.status_code == 200
        assert resp.json()["coupon_code"] == "MEGA50"


class TestCouponEdgeCases:
    async def test_apply_no_min_coupon_to_empty_cart(
        self, client: AsyncClient, auth_headers, seed_coupons,
    ):
        # SAVE10 has no minimum, so it applies to an empty cart with a zero discount.
        headers = await auth_headers()
        resp = await client.post(
            "/api/v1/cart/coupon", json={"code": "SAVE10"}, headers=headers,
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["coupon_applied"] is True
        assert data["discount_paisa"] == 0
        assert data["total_paisa"] == 0

    async def test_code_is_normalised_before_lookup(
        self, client: AsyncClient, auth_headers, seed_products, seed_coupons,
    ):
        # Lowercase + surrounding whitespace must resolve to the seeded "SAVE10".
        headers = await auth_headers()
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[0]), "quantity": 1},
            headers=headers,
        )
        resp = await client.post(
            "/api/v1/cart/coupon", json={"code": "  save10 "}, headers=headers,
        )
        assert resp.status_code == 200
        assert resp.json()["coupon_code"] == "SAVE10"

    async def test_coupon_deactivated_after_apply_is_soft_error(
        self, client: AsyncClient, auth_headers, seed_products, seed_coupons, test_pool,
    ):
        # Apply a valid coupon, then deactivate it out-of-band. GET /cart must not 500
        # or 400 — it surfaces the problem as a soft error so the cart still renders.
        # This is the deliberate counterpart to the hard 400 raised at apply-time.
        headers = await auth_headers()
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[0]), "quantity": 1},
            headers=headers,
        )
        applied = await client.post(
            "/api/v1/cart/coupon", json={"code": "SAVE10"}, headers=headers,
        )
        assert applied.status_code == 200
        assert applied.json()["coupon_applied"] is True

        async with test_pool.acquire() as conn:
            await conn.execute(
                "UPDATE coupons SET is_active = false WHERE code = $1", "SAVE10",
            )

        resp = await client.get("/api/v1/cart", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["coupon_applied"] is False
        assert data["coupon_error"] == "inactive"
        assert data["discount_paisa"] == 0
        # Still attached — a soft error, not an automatic removal.
        assert data["coupon_code"] == "SAVE10"


class TestRemoveCoupon:
    async def test_remove_coupon(
        self, client: AsyncClient, auth_headers, seed_products, seed_coupons,
    ):
        headers = await auth_headers()
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[0]), "quantity": 1},
            headers=headers,
        )
        await client.post(
            "/api/v1/cart/coupon",
            json={"code": "SAVE10"},
            headers=headers,
        )

        resp = await client.delete("/api/v1/cart/coupon", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["coupon_code"] is None
        assert data["coupon_applied"] is False
        assert data["discount_paisa"] == 0


class TestCouponMathE2E:
    async def test_percentage_e2e(
        self, client: AsyncClient, auth_headers, seed_products, seed_coupons,
    ):
        headers = await auth_headers()
        # Wireless Mouse ₹499 × 2 = ₹998 (99800 paisa)
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[0]), "quantity": 2},
            headers=headers,
        )
        resp = await client.post(
            "/api/v1/cart/coupon",
            json={"code": "SAVE10"},
            headers=headers,
        )
        data = resp.json()
        assert data["subtotal_paisa"] == 99800
        assert data["discount_paisa"] == 9980
        assert data["total_paisa"] == 89820

    async def test_flat_e2e(
        self, client: AsyncClient, auth_headers, seed_products, seed_coupons,
    ):
        headers = await auth_headers()
        # USB-C Hub ₹1,299 (129900 paisa) — meets FLAT500 min ₹1,000
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[1]), "quantity": 1},
            headers=headers,
        )
        resp = await client.post(
            "/api/v1/cart/coupon",
            json={"code": "FLAT500"},
            headers=headers,
        )
        data = resp.json()
        assert data["subtotal_paisa"] == 129900
        assert data["discount_paisa"] == 50000
        assert data["total_paisa"] == 79900

    async def test_flat_capped_at_subtotal(
        self, client: AsyncClient, auth_headers, test_pool,
    ):
        headers = await auth_headers()

        async with test_pool.acquire() as conn:
            row = await conn.fetchrow(
                "INSERT INTO products (name, description, price_paisa) VALUES ($1, $2, $3) RETURNING id",
                "Cheap Item",
                "Very cheap",
                3000,
            )
            await conn.execute(
                """
                INSERT INTO coupons (code, discount_type, discount_value, is_active)
                VALUES ($1, $2, $3, $4)
                """,
                "BIGFLAT",
                "flat",
                100000,
                True,
            )

        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(row["id"]), "quantity": 1},
            headers=headers,
        )
        resp = await client.post(
            "/api/v1/cart/coupon",
            json={"code": "BIGFLAT"},
            headers=headers,
        )
        data = resp.json()
        assert data["subtotal_paisa"] == 3000
        assert data["discount_paisa"] == 3000
        assert data["total_paisa"] == 0

    async def test_mega50_capped(
        self, client: AsyncClient, auth_headers, seed_products, seed_coupons,
    ):
        headers = await auth_headers()
        # Mechanical Keyboard ₹2,999 (299900 paisa)
        # MEGA50 = 50% off capped at ₹750 (75000 paisa)
        # 50% of 299900 = 149950, capped at 75000
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[2]), "quantity": 1},
            headers=headers,
        )
        resp = await client.post(
            "/api/v1/cart/coupon",
            json={"code": "MEGA50"},
            headers=headers,
        )
        data = resp.json()
        assert data["subtotal_paisa"] == 299900
        assert data["discount_paisa"] == 75000
        assert data["total_paisa"] == 224900
