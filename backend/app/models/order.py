"""订单域：订单/明细/状态日志/幂等键（FR-3-*，D-3/D-4）。"""
import datetime as dt

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..db.base import Base, StoreScopeMixin, TimestampMixin

ORDER_STATUSES = (
    "pending_payment",  # 快餐/扫码先付场景的中间态
    "placed",
    "cooking",
    "served",
    "paid",
    "canceled",
    "refunded",
)
ITEM_STATUSES = ("placed", "cooking", "served", "canceled")
ORDER_SOURCES = ("dine", "scan", "fastfood", "delivery")

# D-3：状态机白名单转移表（service 层与 DB 双重约束）
ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "pending_payment": {"placed", "canceled"},
    "placed": {"cooking", "canceled"},
    "cooking": {"served", "canceled"},
    "served": {"paid", "canceled"},
    "paid": {"refunded"},
    "canceled": set(),
    "refunded": set(),
}


class Order(Base, StoreScopeMixin, TimestampMixin):
    __tablename__ = "orders"
    __table_args__ = (
        Index("ix_orders_store_status_created", "store_id", "status", "created_at"),
        Index("ix_orders_store_pickup", "store_id", "pickup_no"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="placed")
    table_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    pickup_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    guest_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    operator_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 金额（分，D-1）
    discount_cents: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    fee_cents: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    total_cents: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    # FR-3-7 超时取消
    cancel_reason: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    # FR-4-4/FR-4-3
    paid_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    refunded_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # 幂等键（D-4）：同键重复请求返回首次结果
    idempotency_key: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)


class OrderItem(Base, TimestampMixin):
    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(Integer, ForeignKey("orders.id"), nullable=False, index=True)
    menu_item_id: Mapped[int] = mapped_column(Integer, nullable=False)
    # §6 关键约束：下单时刻快照，改价不影响历史复算
    name_snapshot: Mapped[str] = mapped_column(String(128), nullable=False)
    unit_price_cents_snapshot: Mapped[int] = mapped_column(BigInteger, nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    flavor: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    parent_item_id: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 套餐子行
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="placed")

    @property
    def line_amount_cents(self) -> int:
        return self.unit_price_cents_snapshot * self.quantity


class OrderStatusLog(Base, TimestampMixin):
    """FR-3-4：每次流转记录操作人与时间；只追加不更新。"""

    __tablename__ = "order_status_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(Integer, ForeignKey("orders.id"), nullable=False, index=True)
    from_status: Mapped[str] = mapped_column(String(16), nullable=False)
    to_status: Mapped[str] = mapped_column(String(16), nullable=False)
    operator_id: Mapped[int | None] = mapped_column(Integer, nullable=True)


class IdempotencyKey(Base, TimestampMixin):
    """D-4：POST 幂等表；key 唯一，重复请求返回 response_snapshot。"""

    __tablename__ = "idempotency_keys"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    endpoint: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    response_snapshot: Mapped[dict] = mapped_column(
        __import__("sqlalchemy").JSON, nullable=False, default=dict
    )
