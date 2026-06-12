import pytest
from httpx import AsyncClient


class TestCartIsolation:
    async def test_users_cannot_see_each_others_carts(
        self, client: AsyncClient, auth_headers, seed_products,
    ):
        alice = await auth_headers("alice@test.com", "password123")
        bob = await auth_headers("bob@test.com", "password123")
        pid = str(seed_products[0])

        await client.post(
            "/api/v1/cart/items",
            json={"product_id": pid, "quantity": 3},
            headers=alice,
        )

        resp = await client.get("/api/v1/cart", headers=bob)
        assert resp.status_code == 200
        assert resp.json()["items"] == []

    async def test_alice_cart_unchanged_after_bob_adds(
        self, client: AsyncClient, auth_headers, seed_products,
    ):
        alice = await auth_headers("alice@test.com", "password123")
        bob = await auth_headers("bob@test.com", "password123")

        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[0]), "quantity": 1},
            headers=alice,
        )
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[1]), "quantity": 5},
            headers=bob,
        )

        resp = await client.get("/api/v1/cart", headers=alice)
        data = resp.json()
        assert len(data["items"]) == 1
        assert data["items"][0]["quantity"] == 1


class TestQuantityBoundaries:
    async def test_quantity_exactly_999(
        self, client: AsyncClient, auth_headers, seed_products,
    ):
        headers = await auth_headers()
        resp = await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[0]), "quantity": 999},
            headers=headers,
        )
        assert resp.status_code == 201
        assert resp.json()["items"][0]["quantity"] == 999

    async def test_quantity_exactly_1(
        self, client: AsyncClient, auth_headers, seed_products,
    ):
        headers = await auth_headers()
        resp = await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[0]), "quantity": 1},
            headers=headers,
        )
        assert resp.status_code == 201
        assert resp.json()["items"][0]["quantity"] == 1

    async def test_negative_quantity_rejected(
        self, client: AsyncClient, auth_headers, seed_products,
    ):
        headers = await auth_headers()
        resp = await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[0]), "quantity": -1},
            headers=headers,
        )
        assert resp.status_code == 422

    async def test_update_to_max(
        self, client: AsyncClient, auth_headers, seed_products,
    ):
        headers = await auth_headers()
        pid = str(seed_products[0])
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": pid, "quantity": 1},
            headers=headers,
        )
        resp = await client.patch(
            f"/api/v1/cart/items/{pid}",
            json={"quantity": 999},
            headers=headers,
        )
        assert resp.status_code == 200
        assert resp.json()["items"][0]["quantity"] == 999

    async def test_update_above_max_rejected(
        self, client: AsyncClient, auth_headers, seed_products,
    ):
        headers = await auth_headers()
        pid = str(seed_products[0])
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": pid, "quantity": 1},
            headers=headers,
        )
        resp = await client.patch(
            f"/api/v1/cart/items/{pid}",
            json={"quantity": 1000},
            headers=headers,
        )
        assert resp.status_code == 422


class TestDiscountExceedsSubtotal:
    async def test_flat_discount_greater_than_subtotal(
        self, client: AsyncClient, auth_headers, test_pool,
    ):
        headers = await auth_headers()

        async with test_pool.acquire() as conn:
            row = await conn.fetchrow(
                "INSERT INTO products (name, description, price_paisa) VALUES ($1, $2, $3) RETURNING id",
                "Tiny Item",
                "Costs very little",
                1000,
            )
            await conn.execute(
                """
                INSERT INTO coupons (code, discount_type, discount_value, is_active)
                VALUES ($1, $2, $3, $4)
                """,
                "HUGEFLAT",
                "flat",
                500000,
                True,
            )

        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(row["id"]), "quantity": 1},
            headers=headers,
        )
        resp = await client.post(
            "/api/v1/cart/coupon",
            json={"code": "HUGEFLAT"},
            headers=headers,
        )
        data = resp.json()
        assert data["subtotal_paisa"] == 1000
        assert data["discount_paisa"] == 1000
        assert data["total_paisa"] == 0

    async def test_hundred_percent_discount(
        self, client: AsyncClient, auth_headers, seed_products, test_pool,
    ):
        headers = await auth_headers()

        async with test_pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO coupons (code, discount_type, discount_value, is_active)
                VALUES ($1, $2, $3, $4)
                """,
                "FREE100",
                "percentage",
                100,
                True,
            )

        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[0]), "quantity": 1},
            headers=headers,
        )
        resp = await client.post(
            "/api/v1/cart/coupon",
            json={"code": "FREE100"},
            headers=headers,
        )
        data = resp.json()
        assert data["discount_paisa"] == 49900
        assert data["total_paisa"] == 0
        assert data["coupon_applied"] is True


class TestCartResponseFormat:
    async def test_response_includes_display_strings(
        self, client: AsyncClient, auth_headers, seed_products,
    ):
        headers = await auth_headers()
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[0]), "quantity": 1},
            headers=headers,
        )
        resp = await client.get("/api/v1/cart", headers=headers)
        data = resp.json()

        assert data["subtotal_display"] == "₹499.00"
        assert data["total_display"] == "₹499.00"
        assert data["items"][0]["unit_price_display"] == "₹499.00"
        assert data["items"][0]["line_total_display"] == "₹499.00"
