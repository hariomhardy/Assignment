import asyncio

import asyncpg
from fastapi import APIRouter, Depends, Query

from app.database import get_pool
from app.domain.money import Money
from app.exceptions import NotFoundError
from app.repositories import product_repo
from app.schemas.product import ProductListResponse, ProductResponse

router = APIRouter()


@router.get("", response_model=ProductListResponse)
async def list_products(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    pool: asyncpg.Pool = Depends(get_pool),
):
    async def _fetch_rows() -> list[asyncpg.Record]:
        async with pool.acquire() as conn:
            return await product_repo.list_active(conn, skip, limit)

    async def _fetch_count() -> int:
        async with pool.acquire() as conn:
            return await product_repo.count_active(conn)

    rows, total = await asyncio.gather(_fetch_rows(), _fetch_count())

    products = [
        ProductResponse(
            id=str(r["id"]),
            name=r["name"],
            description=r["description"],
            price_paisa=r["price_paisa"],
            price_display=Money(r["price_paisa"]).to_display(),
        )
        for r in rows
    ]
    return ProductListResponse(
        products=products, total=total, skip=skip, limit=limit,
    )


@router.get("/{product_id}", response_model=ProductResponse)
async def get_product(
    product_id: str,
    pool: asyncpg.Pool = Depends(get_pool),
):
    from uuid import UUID

    try:
        pid = UUID(product_id)
    except ValueError:
        raise NotFoundError("Product not found", code="PRODUCT_NOT_FOUND")

    async with pool.acquire() as conn:
        row = await product_repo.find_by_id(conn, pid)

    if not row:
        raise NotFoundError("Product not found", code="PRODUCT_NOT_FOUND")

    return ProductResponse(
        id=str(row["id"]),
        name=row["name"],
        description=row["description"],
        price_paisa=row["price_paisa"],
        price_display=Money(row["price_paisa"]).to_display(),
    )
