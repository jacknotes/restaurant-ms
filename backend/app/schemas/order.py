"""桌台/订单/支付请求响应模型（与 api-spec.yaml 对齐）。"""
from pydantic import BaseModel, Field

from .common import MoneyCents, Quantity


class TableIn(BaseModel):
    name: str = Field(min_length=1, max_length=32)
    zone: str = ""
    capacity: int = Field(default=4, ge=1, le=50)


class TableOut(BaseModel):
    id: int
    name: str
    zone: str
    capacity: int
    status: str


class TransferIn(BaseModel):
    target_table_id: int
    mode: str = Field(pattern="^(move|merge)$")


class OrderItemIn(BaseModel):
    menu_item_id: int
    variant_name: str | None = None
    flavor: str = ""
    note: str = ""
    combo_id: int | None = None
    main_choice_name: str | None = None
    quantity: Quantity = 1


class OrderCreateIn(BaseModel):
    source: str = Field(pattern="^(dine|scan|fastfood|delivery)$")
    table_id: int | None = None
    guest_count: int | None = Field(default=None, ge=1)
    items: list[OrderItemIn] = Field(min_length=1)


class OrderItemAddIn(BaseModel):
    items: list[OrderItemIn] = Field(min_length=1)


class StatusIn(BaseModel):
    to_status: str


class OrderItemOut(BaseModel):
    id: int
    menu_item_id: int
    name_snapshot: str
    unit_price_cents_snapshot: int
    quantity: int
    line_amount_cents: int
    flavor: str
    note: str
    parent_item_id: int | None
    status: str


class OrderOut(BaseModel):
    id: int
    store_id: int
    source: str
    status: str
    table_id: int | None
    pickup_no: int | None
    discount_cents: int
    fee_cents: int
    total_cents: int
    cancel_reason: str
    items: list[OrderItemOut]
    created_at: str | None = None


class CheckoutIn(BaseModel):
    order_id: int
    splits: list[dict] = Field(min_length=1)  # [{channel, amount_cents}]
    discount_cents: MoneyCents = 0


class RefundIn(BaseModel):
    reason: str = ""


class KdsItemStatusIn(BaseModel):
    status: str = Field(pattern="^(cooking|served)$")


class MenuItemIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    category_id: int
    price_cents: MoneyCents
    image_url: str = ""
    flavor_options: list[str] = []
    variants: list[dict] = []


class MenuItemStatusIn(BaseModel):
    item_ids: list[int] = Field(min_length=1)
    status: str = Field(pattern="^(on|soldout|off)$")


class CategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=32)


class SetupIn(BaseModel):
    store: dict
    admin_user: dict
    tables: list[dict] = []
    menu: list[dict] = []
