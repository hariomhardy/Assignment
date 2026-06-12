"""The HTTP error contract: every error — validation or domain — uses one envelope.

Clients should switch on a single shape, ``{"error": {"code", "message", ...}}``,
rather than handling FastAPI's default ``{"detail": [...]}`` for 422s separately.
"""

from httpx import AsyncClient


class TestErrorEnvelope:
    async def test_validation_error_uses_error_envelope(
        self, client: AsyncClient, auth_headers, seed_products,
    ):
        headers = await auth_headers()
        resp = await client.post(
            "/api/v1/cart/items",
            json={"product_id": str(seed_products[0]), "quantity": 1000},
            headers=headers,
        )
        assert resp.status_code == 422
        body = resp.json()
        assert "detail" not in body
        assert body["error"]["code"] == "VALIDATION_ERROR"
        assert isinstance(body["error"]["details"], list)

    async def test_domain_error_uses_same_envelope(
        self, client: AsyncClient, auth_headers,
    ):
        headers = await auth_headers()
        resp = await client.post(
            "/api/v1/cart/items",
            json={
                "product_id": "00000000-0000-0000-0000-000000000000",
                "quantity": 1,
            },
            headers=headers,
        )
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "PRODUCT_NOT_FOUND"
