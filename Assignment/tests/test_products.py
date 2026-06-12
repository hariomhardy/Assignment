import pytest
from httpx import AsyncClient


class TestListProducts:
    async def test_empty_list(self, client: AsyncClient):
        resp = await client.get("/api/v1/products")
        assert resp.status_code == 200
        data = resp.json()
        assert data["products"] == []
        assert data["total"] == 0

    async def test_list_active_only(self, client: AsyncClient, seed_products, test_pool):
        async with test_pool.acquire() as conn:
            await conn.execute(
                "UPDATE products SET is_active = false WHERE id = $1",
                seed_products[0],
            )

        resp = await client.get("/api/v1/products")
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] == 5
        assert len(data["products"]) == 5

        product_ids = [p["id"] for p in data["products"]]
        assert str(seed_products[0]) not in product_ids

    async def test_pagination(self, client: AsyncClient, seed_products):
        resp = await client.get("/api/v1/products?skip=0&limit=2")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["products"]) == 2
        assert data["total"] == 6
        assert data["skip"] == 0
        assert data["limit"] == 2

    async def test_pagination_offset(self, client: AsyncClient, seed_products):
        resp = await client.get("/api/v1/products?skip=4&limit=10")
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["products"]) == 2

    async def test_product_has_price_display(self, client: AsyncClient, seed_products):
        resp = await client.get("/api/v1/products")
        product = resp.json()["products"][0]
        assert "price_display" in product
        assert product["price_display"].startswith("₹")


class TestGetProduct:
    async def test_get_by_id(self, client: AsyncClient, seed_products):
        pid = str(seed_products[0])
        resp = await client.get(f"/api/v1/products/{pid}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == pid
        assert data["name"] == "Wireless Mouse"
        assert data["price_paisa"] == 49900

    async def test_not_found(self, client: AsyncClient):
        from uuid import uuid4

        resp = await client.get(f"/api/v1/products/{uuid4()}")
        assert resp.status_code == 404

    async def test_inactive_product_not_found(
        self, client: AsyncClient, seed_products, test_pool,
    ):
        async with test_pool.acquire() as conn:
            await conn.execute(
                "UPDATE products SET is_active = false WHERE id = $1",
                seed_products[0],
            )

        resp = await client.get(f"/api/v1/products/{seed_products[0]}")
        assert resp.status_code == 404

    async def test_invalid_uuid(self, client: AsyncClient):
        resp = await client.get("/api/v1/products/not-a-uuid")
        assert resp.status_code == 404
