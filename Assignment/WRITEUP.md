# Write-Up

## What did I ask the AI to do vs. decide myself?

I used AI as an implementation accelerator — generating boilerplate, writing test cases, and drafting documentation. Every architectural decision was mine. All below document is generated from conversation logs from the AI used haiku-4.5 for the implementation:

- **Strategy + Factory + Registry pattern** for discounts — I chose this to show extensibility. The AI's first instinct was a simpler if/else. I overrode it. 
- **Raw SQL + asyncpg over ORM** — the AI initially scaffolded SQLAlchemy + Alembic. I rejected that entirely. Hand-written SQL gives full query control and eliminates ORM surprises (lazy loading, N+1, session state). For a project this size, an ORM adds complexity without benefit.
- **Repository pattern** — I separated SQL from business logic into thin repository functions. The AI would have embedded SQL in service functions. Repositories make services unit-testable without a database.
- **Money as a frozen value object** — the AI was comfortable with raw integers. I wrapped them in a `Money` dataclass to enforce invariants (non-negative, type-safe arithmetic, `divmod`-based display with zero floats).
- **Structured error codes** — the AI used FastAPI's default `{"detail": "..."}`. I added machine-readable `code` fields to `DomainError` so frontends can switch on error types without string parsing.

The AI handled: generating Pydantic schemas from my API design, writing repetitive CRUD queries, expanding test cases from my test plan, and formatting markdown.

## Where did I override or correct the AI?

1. **Rejected ORM + Alembic** — the AI set up SQLAlchemy models and Alembic migrations. I replaced all of it with `schema.sql` + raw asyncpg. Simpler dependency tree, simpler mental model.
2. **Rejected simplifying the Strategy pattern** — the AI suggested plain if/else for two discount types. I kept Strategy + Registry because the protocol signature accepts `items`, making future item-aware discounts (volume, BOGO) a one-file addition.
3. **Fixed `datetime.utcnow()`** — the AI used the deprecated API. I corrected it to `datetime.now(UTC)` — this project declares Python 3.12.
4. **Enforced async + connection pooling** — the AI's initial design used synchronous SQLAlchemy. I required async throughout with explicit pool sizing (`min_size=5`, `max_size=20`).
5. **Collapsed four exception handlers into one** — the AI generated a handler per exception type. I consolidated to a single `DomainError` handler with a status map, then extended the *same* `{"error": {...}}` envelope to validation (422) and unhandled (500) errors so clients parse one shape everywhere.
6. **Unified the coupon-validation logic** — an earlier pass had the active/expired/min-total checks in *both* the apply-coupon service and the pricing engine, with the service doing raw-paisa subtotal math on the side. I collapsed them: the engine is the only validator, and the service just maps its `CouponErrorKind` verdict to HTTP. One rule now lives in one place.
7. **Hardened concurrency** — added a per-cart `SELECT ... FOR UPDATE` lock (closing the coupon check-then-write race) layered over the atomic upsert, and moved bcrypt onto a dedicated bounded thread pool so a login burst can't starve asyncio's shared default executor.

## Two or three biggest trade-offs

1. **Raw SQL vs. ORM** — raw SQL means writing every query by hand, including JOINs and upserts. The upside: no ORM magic, no N+1, no migration tool dependency. The downside: no automatic schema sync — if the schema changes, queries must be updated manually. For this project's scope (5 tables), the trade-off favors raw SQL. At 50+ tables, I'd reconsider.

2. **No refresh tokens** — JWTs expire in 30 minutes with no refresh mechanism. This means users re-login after 30 minutes. For a take-home, this is acceptable. Production would add refresh token rotation with a Redis-backed revocation list. I chose simplicity over completeness here.

3. **One coupon-validation path, two presentations** — validity (active, not expired, min-total met) lives only in the pricing engine. `apply_coupon` runs the engine and, on failure, maps the typed `CouponErrorKind` to a hard 400; every cart *read* runs the same engine and surfaces a **soft** error in the response body if a previously-applied coupon has since gone invalid (items removed, or an admin deactivated it). The trade-off is deliberate: apply-time is strict (clear, immediate feedback) while read-time is lenient (the cart still renders). The alternative — validating only at apply-time — would let a cart display a stale, no-longer-valid discount. Collapsing the formerly-duplicated checks into a single source is what makes these two behaviors guaranteed-consistent rather than two copies that can drift.

## What's missing?

- **Rate limiting** on auth endpoints — brute-force protection would use `slowapi` middleware or a reverse proxy.
- **Idempotency keys** — `POST /cart/items` is not idempotent. A retried request double-increments quantity. Production would add an `Idempotency-Key` header with TTL-based dedup.
- **Refresh tokens** — no token renewal. Re-login required after 30 minutes.
- **Product deactivation handling** — if a product is deactivated while in a cart, the cart still references it. Production would flag or filter these items.
- **Argon2id hashing** — bcrypt is used directly (cost-configurable, on a dedicated thread pool); `argon2-cffi` would be the next step for memory-hard hashing.
- **Schema migration tooling** — `schema.sql` with `IF NOT EXISTS` is gated behind `RUN_SCHEMA_ON_STARTUP` and works for initial/dev deployment, but doesn't handle evolution. Production would add Alembic with a version table (and turn the startup bootstrap off).
- **Metrics & tracing** — structured JSON logging with per-request `request_id` correlation is in place; still missing are Prometheus counters/histograms and distributed tracing (OpenTelemetry).
