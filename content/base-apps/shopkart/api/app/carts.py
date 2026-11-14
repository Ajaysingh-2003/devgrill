"""Cart sync: the storefront saves the shopper's cart on every change, kept in Valkey for a day."""

from __future__ import annotations

import logging

import redis
from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from app.cache import client

log = logging.getLogger("carts")
router = APIRouter()


class CartItem(BaseModel):
    product_id: int
    quantity: int = Field(ge=1, le=999)
    size: str | None = Field(default=None, max_length=20)
    colour: str | None = Field(default=None, max_length=30)


class Cart(BaseModel):
    user_id: int
    items: list[CartItem] = Field(max_length=500)


@router.post("/carts", status_code=204)
def save_cart(cart: Cart) -> Response:
    """Save the shopper's cart (the storefront sends it on every change)."""
    try:
        client.set(f"cart:{cart.user_id}", cart.model_dump_json(), ex=86400)
    except redis.RedisError:
        log.warning("cart not saved: cache unavailable")
    return Response(status_code=204)
