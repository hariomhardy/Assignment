from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from jose import jwt

from app.config import settings


def _make_token(claims: dict, *, secret: str | None = None) -> str:
    return jwt.encode(claims, secret or settings.SECRET_KEY, algorithm="HS256")


class TestSignup:
    async def test_signup_success(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/signup",
            json={"email": "new@test.com", "password": "secret123"},
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["email"] == "new@test.com"
        assert "id" in data

    async def test_signup_duplicate_email(self, client: AsyncClient):
        body = {"email": "dup@test.com", "password": "secret123"}
        resp1 = await client.post("/api/v1/auth/signup", json=body)
        assert resp1.status_code == 201

        resp2 = await client.post("/api/v1/auth/signup", json=body)
        assert resp2.status_code == 409
        assert resp2.json()["error"]["code"] == "EMAIL_TAKEN"

    async def test_signup_short_password(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/signup",
            json={"email": "x@test.com", "password": "12345"},
        )
        assert resp.status_code == 422


class TestLogin:
    async def test_login_success(self, client: AsyncClient):
        await client.post(
            "/api/v1/auth/signup",
            json={"email": "login@test.com", "password": "secret123"},
        )
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": "login@test.com", "password": "secret123"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"

    async def test_login_wrong_password(self, client: AsyncClient):
        await client.post(
            "/api/v1/auth/signup",
            json={"email": "wrong@test.com", "password": "secret123"},
        )
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": "wrong@test.com", "password": "badpassword"},
        )
        assert resp.status_code == 401

    async def test_login_nonexistent_user(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"email": "ghost@test.com", "password": "secret123"},
        )
        assert resp.status_code == 401


class TestProtectedEndpoints:
    async def test_no_token(self, client: AsyncClient):
        resp = await client.get("/api/v1/cart")
        assert resp.status_code == 401

    async def test_invalid_token(self, client: AsyncClient):
        resp = await client.get(
            "/api/v1/cart",
            headers={"Authorization": "Bearer invalid.token.here"},
        )
        assert resp.status_code == 401

    async def test_valid_token_works(self, client: AsyncClient, auth_headers):
        headers = await auth_headers()
        resp = await client.get("/api/v1/cart", headers=headers)
        assert resp.status_code == 200


class TestTokenEdgeCases:
    async def test_expired_token_distinct_code(self, client: AsyncClient):
        token = _make_token({
            "sub": "11111111-1111-1111-1111-111111111111",
            "email": "a@test.com",
            "exp": datetime.now(UTC) - timedelta(minutes=1),
        })
        resp = await client.get(
            "/api/v1/cart", headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "TOKEN_EXPIRED"

    async def test_missing_claims_rejected(self, client: AsyncClient):
        token = _make_token({"foo": "bar"})  # validly signed, but no sub/email
        resp = await client.get(
            "/api/v1/cart", headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "INVALID_TOKEN"

    async def test_wrong_signature_rejected(self, client: AsyncClient):
        token = _make_token(
            {"sub": "x", "email": "a@test.com"}, secret="not-the-real-secret",
        )
        resp = await client.get(
            "/api/v1/cart", headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "INVALID_TOKEN"

    async def test_non_bearer_scheme_rejected(self, client: AsyncClient):
        resp = await client.get(
            "/api/v1/cart", headers={"Authorization": "Basic dXNlcjpwYXNz"},
        )
        assert resp.status_code == 401
