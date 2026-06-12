"""Concurrency tests.

These exercise the two mechanisms that keep a single cart correct under parallel
requests: the atomic `INSERT ... ON CONFLICT` upsert and the per-cart `SELECT ... FOR
UPDATE` row lock. They fire genuinely-concurrent requests with asyncio.gather (the test
pool has enough connections that they run in parallel, not single-file).
"""

import asyncio

from httpx import AsyncClient


class TestConcurrentCartMutations:
    async def test_concurrent_adds_same_product_accumulate(
        self, client: AsyncClient, auth_headers, seed_products,
    ):
        """N concurrent "add the same product" requests must not lose an increment.

        Without the atomic upsert this is the classic read-modify-write race (both
        readers see quantity=k, both write k+1). The final quantity must equal the
        exact sum of every concurrent add.
        """
        headers = await auth_headers()
        product_id = str(seed_products[0])
        n, per_add = 10, 2

        responses = await asyncio.gather(*[
            client.post(
                "/api/v1/cart/items",
                json={"product_id": product_id, "quantity": per_add},
                headers=headers,
            )
            for _ in range(n)
        ])

        assert all(r.status_code == 201 for r in responses)

        final = (await client.get("/api/v1/cart", headers=headers)).json()
        assert len(final["items"]) == 1
        assert final["items"][0]["quantity"] == n * per_add

    async def test_concurrent_adds_and_coupon_keep_cart_consistent(
        self, client: AsyncClient, auth_headers, seed_products, seed_coupons,
    ):
        """Interleaved adds + a coupon apply must leave an internally consistent cart.

        The per-cart row lock serialises these multi-step read-modify-write operations,
        so regardless of interleaving the final state has exact quantities and the
        pricing invariants hold (subtotal == sum of line totals, total == subtotal -
        discount).
        """
        headers = await auth_headers()
        p0, p1 = str(seed_products[0]), str(seed_products[1])

        ops = []
        for _ in range(5):
            ops.append(client.post(
                "/api/v1/cart/items",
                json={"product_id": p0, "quantity": 1},
                headers=headers,
            ))
            ops.append(client.post(
                "/api/v1/cart/items",
                json={"product_id": p1, "quantity": 1},
                headers=headers,
            ))
        ops.append(client.post(
            "/api/v1/cart/coupon", json={"code": "SAVE10"}, headers=headers,
        ))

        results = await asyncio.gather(*ops, return_exceptions=True)
        for r in results:
            assert not isinstance(r, Exception), r
            assert r.status_code in (200, 201)

        final = (await client.get("/api/v1/cart", headers=headers)).json()
        quantities = {it["product_id"]: it["quantity"] for it in final["items"]}
        assert quantities[p0] == 5
        assert quantities[p1] == 5

        # Pricing invariants hold on the final, settled state.
        assert final["subtotal_paisa"] == sum(
            it["line_total_paisa"] for it in final["items"]
        )
        assert final["total_paisa"] == (
            final["subtotal_paisa"] - final["discount_paisa"]
        )

    async def test_concurrent_signups_same_email_yield_one_user(
        self, client: AsyncClient,
    ):
        """Racing signups for one email: exactly one 201, the rest 409 (no 500s).

        The unique constraint + caught UniqueViolationError make this safe even though
        the existence check and the insert are not a single atomic statement.
        """
        body = {"email": "race@test.com", "password": "secret123"}
        results = await asyncio.gather(*[
            client.post("/api/v1/auth/signup", json=body) for _ in range(8)
        ])
        codes = [r.status_code for r in results]
        assert codes.count(201) == 1
        assert all(c in (201, 409) for c in codes)
