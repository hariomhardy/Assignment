from __future__ import annotations

import json
from typing import Annotated

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Sentinel default that must never reach production — checked in the validator below.
INSECURE_SECRET_DEFAULT = "change-me-to-a-random-secret"


class Settings(BaseSettings):
    # Deployment environment. Anything in {"prod", "production"} turns on fail-fast
    # safety checks (see _enforce_production_safety).
    ENVIRONMENT: str = "dev"

    DATABASE_URL: str = "postgresql://cart_user:cart_pass@localhost:5432/cart_db"
    TEST_DATABASE_URL: str = "postgresql://cart_user:cart_pass@localhost:5432/cart_db_test"

    SECRET_KEY: str = INSECURE_SECRET_DEFAULT
    JWT_EXPIRY_MINUTES: int = 30

    # CORS allowlist. A wildcard origin combined with credentials is rejected by
    # browsers (fetch spec), so we keep an explicit list. We authenticate with a
    # bearer header rather than cookies, so the list only needs the trusted frontends.
    # Accepts JSON (["https://a"]) or a comma-separated string in the env. NoDecode
    # disables pydantic-settings' built-in JSON decode so the validator below owns parsing.
    CORS_ORIGINS: Annotated[list[str], NoDecode] = [
        "http://localhost:3000",
        "http://localhost:8080",
    ]

    # Apply schema.sql at startup. Handy for dev/test; an anti-pattern in production
    # (concurrent replicas racing on DDL, no migration history) — gated off there in
    # favour of a migration tool (e.g. Alembic).
    RUN_SCHEMA_ON_STARTUP: bool = True

    # Password hashing is CPU-bound but runs in C and releases the GIL, so it belongs
    # on a dedicated, bounded thread pool. Bounding it stops a login/signup storm from
    # saturating the event loop's shared default executor. Tune to the host's cores.
    PASSWORD_HASH_WORKERS: int = 4
    BCRYPT_ROUNDS: int = 12

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @field_validator("CORS_ORIGINS", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            if stripped.startswith("["):
                return json.loads(stripped)
            return [origin.strip() for origin in stripped.split(",") if origin.strip()]
        return value

    @model_validator(mode="after")
    def _enforce_production_safety(self) -> Settings:
        if self.ENVIRONMENT.lower() in {"prod", "production"}:
            if self.SECRET_KEY == INSECURE_SECRET_DEFAULT or len(self.SECRET_KEY) < 32:
                raise ValueError(
                    "SECRET_KEY must be overridden with a strong secret "
                    "(>= 32 chars) when ENVIRONMENT=production",
                )
            if "*" in self.CORS_ORIGINS:
                raise ValueError(
                    "CORS_ORIGINS must not contain '*' when ENVIRONMENT=production",
                )
        return self


settings = Settings()
