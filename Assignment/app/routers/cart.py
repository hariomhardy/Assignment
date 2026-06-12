from uuid import UUID

import asyncpg
from fastapi import APIRouter, Depends

from app.database import get_pool
from app.dependencies import get_current_user
from app.domain.types import CurrentUser
from app.schemas.cart import (
    AddItemRequest,
    ApplyCouponRequest,
    CartResponse,
    UpdateItemRequest,
)
from app.services import cart as cart_service

router = APIRouter()


@router.get("", response_model=CartResponse)
async def get_cart(
    user: CurrentUser = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_pool),
):
    return await cart_service.get_cart_response(pool, user.id)


@router.post("/items", response_model=CartResponse, status_code=201)
async def add_item(
    body: AddItemRequest,
    user: CurrentUser = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_pool),
):
    return await cart_service.add_item(
        pool, user.id, body.product_id, body.quantity,
    )


@router.patch("/items/{product_id}", response_model=CartResponse)
async def update_item(
    product_id: UUID,
    body: UpdateItemRequest,
    user: CurrentUser = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_pool),
):
    return await cart_service.update_item(
        pool, user.id, product_id, body.quantity,
    )


@router.delete("/items/{product_id}", response_model=CartResponse)
async def remove_item(
    product_id: UUID,
    user: CurrentUser = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_pool),
):
    return await cart_service.remove_item(pool, user.id, product_id)


@router.post("/coupon", response_model=CartResponse)
async def apply_coupon(
    body: ApplyCouponRequest,
    user: CurrentUser = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_pool),
):
    return await cart_service.apply_coupon(pool, user.id, body.code)


@router.delete("/coupon", response_model=CartResponse)
async def remove_coupon(
    user: CurrentUser = Depends(get_current_user),
    pool: asyncpg.Pool = Depends(get_pool),
):
    return await cart_service.remove_coupon(pool, user.id)
