import pytest
from httpx import AsyncClient


class TestEmptyCart:
    async def test_empty_cart_returns_zeros(self, client: AsyncClient, auth_headers):
        headers = await auth_headers()
        resp = await client.get("/api/v1/cart", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["items"] == []
        assert data["subtotal_paisa"] == 0
        assert data["total_paisa"] == 0
        assert data["coupon_applied"] is False


class TestAddItem:
    async def test_add_item(self, client: AsyncClient, auth_headers, seed_products):
        headers = await auth_headers()
        pid = str(seed_products[0])

        resp = await client.post(
            "/api/v1/cart/items",
            json={"product_id": pid, "quantity": 2},
            headers=headers,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert len(data["items"]) == 1
        assert data["items"][0]["product_id"] == pid
        assert data["items"][0]["quantity"] == 2
        assert data["subtotal_paisa"] == 49900 * 2

    async def test_add_same_increments_quantity(
        self, client: AsyncClient, auth_headers, seed_products,
    ):
        headers = await auth_headers()
        pid = str(seed_products[0])

        await client.post(
            "/api/v1/cart/items",
            json={"product_id": pid, "quantity": 1},
            headers=headers,
        )
        resp = await client.post(
            "/api/v1/cart/items",
            json={"product_id": pid, "quantity": 3},
            headers=headers,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["items"][0]["quantity"] == 4

    async def test_add_nonexistent_product(self, client: AsyncClient, auth_headers):
        from uuid import uuid4

        headers = await auth_headers()
        resp = await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(uuid4()), "quantity": 1},
            headers=headers,
        )
        assert resp.status_code == 404

    async def test_add_multiple_products(
        self, client: AsyncClient, auth_headers, seed_products,
    ):
        headers = await auth_headers()
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[0]), "quantity": 1},
            headers=headers,
        )
        resp = await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[1]), "quantity": 2},
            headers=headers,
        )
        assert resp.status_code == 201
        data = resp.json()
        assert len(data["items"]) == 2
        expected = 49900 * 1 + 129900 * 2
        assert data["subtotal_paisa"] == expected


class TestUpdateItem:
    async def test_update_quantity(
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
            json={"quantity": 5},
            headers=headers,
        )
        assert resp.status_code == 200
        assert resp.json()["items"][0]["quantity"] == 5

    async def test_quantity_zero_removes_item(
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
            json={"quantity": 0},
            headers=headers,
        )
        assert resp.status_code == 200
        assert resp.json()["items"] == []

    async def test_update_nonexistent_item(
        self, client: AsyncClient, auth_headers, seed_products,
    ):
        from uuid import uuid4

        headers = await auth_headers()
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[0]), "quantity": 1},
            headers=headers,
        )

        resp = await client.patch(
            f"/api/v1/cart/items/{uuid4()}",
            json={"quantity": 3},
            headers=headers,
        )
        assert resp.status_code == 404


class TestRemoveItem:
    async def test_remove_item(
        self, client: AsyncClient, auth_headers, seed_products,
    ):
        headers = await auth_headers()
        pid = str(seed_products[0])
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": pid, "quantity": 1},
            headers=headers,
        )

        resp = await client.delete(
            f"/api/v1/cart/items/{pid}", headers=headers,
        )
        assert resp.status_code == 200
        assert resp.json()["items"] == []

    async def test_remove_last_item_empty_cart(
        self, client: AsyncClient, auth_headers, seed_products,
    ):
        headers = await auth_headers()
        pid = str(seed_products[0])
        await client.post(
            "/api/v1/cart/items",
            json={"product_id": pid, "quantity": 1},
            headers=headers,
        )
        resp = await client.delete(
            f"/api/v1/cart/items/{pid}", headers=headers,
        )
        data = resp.json()
        assert data["items"] == []
        assert data["subtotal_paisa"] == 0
        assert data["total_paisa"] == 0


class TestMaxQuantityValidation:
    async def test_quantity_above_max_rejected(
        self, client: AsyncClient, auth_headers, seed_products,
    ):
        headers = await auth_headers()
        resp = await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[0]), "quantity": 1000},
            headers=headers,
        )
        assert resp.status_code == 422

    async def test_quantity_zero_rejected_on_add(
        self, client: AsyncClient, auth_headers, seed_products,
    ):
        headers = await auth_headers()
        resp = await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[0]), "quantity": 0},
            headers=headers,
        )
        assert resp.status_code == 422
