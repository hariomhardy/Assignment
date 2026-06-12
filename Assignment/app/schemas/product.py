from pydantic import BaseModel


class ProductResponse(BaseModel):
    id: str
    name: str
    description: str | None
    price_paisa: int
    price_display: str


class ProductListResponse(BaseModel):
    products: list[ProductResponse]
    total: int
    skip: int
    limit: int
