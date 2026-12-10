"""API uchun Pydantic ma'lumot modellari."""

from typing import Literal, Optional
from pydantic import BaseModel, Field


class MenuItemOut(BaseModel):
    id: int
    category_id: int
    category_name: str
    name: str
    aliases: str
    description: str
    ingredients: str
    allergens: str
    price: int
    prep_time_min: int
    calories: int
    is_spicy: bool
    is_vegetarian: bool
    is_available: bool
    upsell_ids: list[int] = Field(default_factory=list)


class CategoryOut(BaseModel):
    id: int
    name: str
    slug: str
    sort_order: int


class AvailabilityUpdate(BaseModel):
    is_available: bool


class CartItemOut(BaseModel):
    menu_item_id: int
    name: str
    unit_price: int
    quantity: int
    subtotal: int
    notes: str = ""


class CartOut(BaseModel):
    session_id: str
    table_number: int
    items: list[CartItemOut]
    total_amount: int
    item_count: int


class CartModifyRequest(BaseModel):
    menu_item_id: int
    quantity: int = Field(default=1, ge=0, le=50)
    table_number: int = Field(default=1, ge=1, le=100)
    notes: str = ""


class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=100)
    message: str = Field(..., min_length=1, max_length=1000)
    table_number: int = Field(default=1, ge=1, le=100)
    language: Literal["uz", "ru", "en"] = "uz"


class ChatResponse(BaseModel):
    reply: str
    language: str
    provider_used: str
    cart: CartOut
    order_confirmed: Optional[dict] = None
    suggested_replies: list[str] = Field(default_factory=list)


class TTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=4000)
    language: Literal["uz", "ru", "en"] = "uz"


class OrderStatusUpdate(BaseModel):
    status: Literal["new", "preparing", "ready", "served", "cancelled"]
