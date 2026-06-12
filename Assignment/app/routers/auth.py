import asyncpg
from fastapi import APIRouter, Depends

from app.database import get_pool
from app.schemas.auth import (
    LoginRequest,
    SignupRequest,
    TokenResponse,
    UserResponse,
)
from app.services import auth as auth_service

router = APIRouter()


@router.post("/signup", response_model=UserResponse, status_code=201)
async def signup(
    body: SignupRequest,
    pool: asyncpg.Pool = Depends(get_pool),
):
    return await auth_service.signup(pool, body.email, body.password)


@router.post("/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    pool: asyncpg.Pool = Depends(get_pool),
):
    token = await auth_service.login(pool, body.email, body.password)
    return TokenResponse(access_token=token)
