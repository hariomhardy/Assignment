# E-commerce Cart & Checkout

A cart and checkout API built with FastAPI, PostgreSQL, and raw asyncpg.

## Prerequisites

- Python 3.12+
- Docker & Docker Compose (for PostgreSQL)

## Setup

### Local (app on host, Postgres in Docker)

```bash
# Start only the Postgres service
docker compose up -d db

# Create virtual environment + install
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"

# Configure (edit values as needed)
cp .env.example .env

# Run the API (schema applies automatically at startup in dev)
uvicorn app.main:app --reload

# Seed demo data (2 users, 6 products, 3 coupons)
python seed.py
```

### Full stack in containers

```bash
# Build the app image and run Postgres + app together
docker compose up --build
# API on http://localhost:8000
```

## Configuration

Settings load from environment / `.env` (see `.env.example`). When `ENVIRONMENT=production`,
the app **refuses to start** with the default/weak `SECRET_KEY` or a wildcard CORS origin.

| Variable | Default | Purpose |
|----------|---------|---------|
| `ENVIRONMENT` | `dev` | `dev` / `test` / `production` — gates fail-fast checks |
| `DATABASE_URL` | local Postgres | asyncpg DSN |
| `SECRET_KEY` | insecure dev value | JWT signing key (must be overridden in prod) |
| `JWT_EXPIRY_MINUTES` | `30` | Access-token lifetime |
| `CORS_ORIGINS` | localhost dev origins | Allowlist (comma-separated or JSON) |
| `RUN_SCHEMA_ON_STARTUP` | `true` | Apply `schema.sql` on boot (turn off in prod; use migrations) |
| `PASSWORD_HASH_WORKERS` | `4` | Threads in the dedicated bcrypt pool |
| `BCRYPT_ROUNDS` | `12` | bcrypt cost factor |

## API

Base URL: `http://localhost:8000`

Interactive docs: [http://localhost:8000/docs](http://localhost:8000/docs)

### Auth

| Method | Endpoint             | Auth | Description                |
|--------|----------------------|------|----------------------------|
| POST   | /api/v1/auth/signup  | No   | Create account             |
| POST   | /api/v1/auth/login   | No   | Get JWT token (30 min)     |

### Products

| Method | Endpoint                   | Auth | Description           |
|--------|----------------------------|------|-----------------------|
| GET    | /api/v1/products           | No   | List active products  |
| GET    | /api/v1/products/{id}      | No   | Product details       |

### Cart

All cart endpoints require `Authorization: Bearer <token>`.

| Method | Endpoint                         | Description                                    |
|--------|----------------------------------|------------------------------------------------|
| GET    | /api/v1/cart                     | Get cart with items, coupon, and computed totals|
| POST   | /api/v1/cart/items               | Add item (atomic upsert)                       |
| PATCH  | /api/v1/cart/items/{product_id}  | Update quantity (0 = remove)                    |
| DELETE | /api/v1/cart/items/{product_id}  | Remove item                                    |
| POST   | /api/v1/cart/coupon              | Apply coupon code                              |
| DELETE | /api/v1/cart/coupon              | Remove applied coupon                          |

### Health

| Endpoint       | Description                                |
|----------------|--------------------------------------------|
| /health        | Liveness — is the process running           |
| /health/ready  | Readiness — is the database reachable       |

## Testing

```bash
# Start PostgreSQL if not running
docker-compose up -d

# Run all tests
pytest -v

# Run with coverage
pytest -v --cov=app
```

The test suite creates a separate `cart_db_test` database automatically.

## Project Structure

```
schema.sql             # DDL — all 5 tables, applied at startup
Dockerfile             # Multi-stage, non-root runtime image
app/
├── main.py            # FastAPI app, lifespan, CORS, error handlers (domain/422/500)
├── config.py          # Settings + fail-fast production validation
├── database.py        # asyncpg connection pool
├── dependencies.py    # JWT auth dependency
├── exceptions.py      # Domain exception hierarchy
├── logging_config.py  # Structured JSON logging + request-id contextvar
├── domain/            # Money value object, pricing types
├── repositories/      # Data access — raw SQL
├── routers/           # HTTP handlers
├── schemas/           # Pydantic request/response models
└── services/          # Business logic (auth, cart, pricing)
tests/
├── conftest.py        # Fixtures: pool, client, auth helpers
├── test_money.py      # Money unit tests + Hypothesis property tests
├── test_pricing.py    # Pricing engine unit tests
├── test_auth.py       # Auth + token edge cases (expired/malformed/missing claims)
├── test_products.py   # Product listing tests
├── test_cart.py       # Cart CRUD tests
├── test_coupons.py    # Coupon apply/remove + soft-error path
├── test_edge_cases.py # Cart isolation, quantity bounds, discount overflow
├── test_concurrency.py# Parallel adds, interleaved coupon, racing signups
└── test_errors.py     # Unified error-envelope contract
```

## Key Design Decisions

- **Integer paisa** — all money stored as integers (1 rupee = 100 paisa). No floats.
- **Strategy pattern** — discount rules are pluggable classes. New discount = new class.
- **Single source of coupon validity** — the pricing engine validates; `apply_coupon` maps its verdict to HTTP. One place to add a rule.
- **Raw SQL + asyncpg** — no ORM. Full control over queries, parameterized binding.
- **Repository pattern** — SQL lives in repository modules, services stay clean.
- **Domain exceptions, one envelope** — typed errors; domain / 422 / 500 all return `{"error": {...}}`.
- **Atomic upsert + per-cart row lock** — `ON CONFLICT` accumulation plus `SELECT ... FOR UPDATE` serialise concurrent writes to one cart (and close the coupon check/write race) without blocking other users.
- **Dedicated bcrypt thread pool** — password hashing runs off the event loop on a bounded pool (bcrypt releases the GIL).
- **Fail-fast prod config** — refuses to boot with a default secret or wildcard CORS when `ENVIRONMENT=production`.

See `DESIGN_DOCUMENT.md` for the full architecture rationale, including the concurrency model and an extension playbook for the live round.
