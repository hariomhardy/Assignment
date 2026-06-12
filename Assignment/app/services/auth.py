import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import TypeVar
from uuid import UUID

import asyncpg
import bcrypt
from jose import jwt
from jose.exceptions import ExpiredSignatureError, JWTError

from app.config import settings
from app.domain.types import CurrentUser
from app.exceptions import AuthenticationError, ConflictError
from app.repositories import user_repo

_T = TypeVar("_T")

# Dedicated, bounded thread pool for password hashing.
#
# bcrypt is CPU-bound, but it runs in C and releases the GIL while hashing, so threads
# give real parallelism here (unlike pure-Python CPU work). We deliberately avoid
# asyncio.to_thread's *shared* default executor: a burst of logins/signups would
# otherwise monopolise it and starve any other blocking call the app offloads. A
# dedicated pool also makes the concurrency ceiling an explicit, tunable knob
# (PASSWORD_HASH_WORKERS) and provides natural backpressure under load.
_password_executor: ThreadPoolExecutor | None = None


def init_password_executor() -> ThreadPoolExecutor:
    """Create the password-hashing pool. Called once at application startup."""
    global _password_executor
    if _password_executor is None:
        _password_executor = ThreadPoolExecutor(
            max_workers=settings.PASSWORD_HASH_WORKERS,
            thread_name_prefix="pwd-hash",
        )
    return _password_executor


def shutdown_password_executor() -> None:
    """Tear the pool down at shutdown, draining in-flight hashes."""
    global _password_executor
    if _password_executor is not None:
        _password_executor.shutdown(wait=True, cancel_futures=True)
        _password_executor = None


def _run_in_password_pool(fn: Callable[[], _T]) -> "asyncio.Future[_T]":
    # If the pool wasn't initialised (e.g. unit tests that don't run the app
    # lifespan), run_in_executor(None, ...) falls back to the default executor.
    loop = asyncio.get_running_loop()
    return loop.run_in_executor(_password_executor, fn)


async def hash_password(password: str) -> str:
    rounds = settings.BCRYPT_ROUNDS

    def _hash() -> str:
        salt = bcrypt.gensalt(rounds)
        return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")

    return await _run_in_password_pool(_hash)


async def verify_password(plain: str, hashed: str) -> bool:
    def _verify() -> bool:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))

    return await _run_in_password_pool(_verify)


def create_access_token(user_id: UUID, email: str) -> str:
    expires = datetime.now(UTC) + timedelta(minutes=settings.JWT_EXPIRY_MINUTES)
    payload = {"sub": str(user_id), "email": email, "exp": expires}
    return jwt.encode(payload, settings.SECRET_KEY, algorithm="HS256")


def decode_token(token: str) -> CurrentUser:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])
    except ExpiredSignatureError:
        # Distinct from a malformed/forged token: clients can react by refreshing.
        raise AuthenticationError("Token has expired", code="TOKEN_EXPIRED")
    except JWTError:
        raise AuthenticationError(
            "Invalid authentication token", code="INVALID_TOKEN",
        )

    user_id = payload.get("sub")
    email = payload.get("email")
    if not user_id or not email:
        raise AuthenticationError(
            "Invalid authentication token", code="INVALID_TOKEN",
        )
    try:
        parsed_id = UUID(str(user_id))
    except ValueError:
        raise AuthenticationError(
            "Invalid authentication token", code="INVALID_TOKEN",
        )
    return CurrentUser(id=parsed_id, email=email)


async def signup(pool: asyncpg.Pool, email: str, password: str) -> dict:
    async with pool.acquire() as conn:
        existing = await user_repo.find_by_email(conn, email)
        if existing:
            raise ConflictError("Email already registered", code="EMAIL_TAKEN")
        password_hash = await hash_password(password)
        try:
            user = await user_repo.create(conn, email, password_hash)
        except asyncpg.UniqueViolationError:
            raise ConflictError("Email already registered", code="EMAIL_TAKEN")
        return {"id": str(user["id"]), "email": user["email"]}


async def login(pool: asyncpg.Pool, email: str, password: str) -> str:
    async with pool.acquire() as conn:
        user = await user_repo.find_by_email(conn, email)
        if not user or not await verify_password(password, user["password_hash"]):
            raise AuthenticationError("Invalid email or password")
        return create_access_token(user["id"], user["email"])
