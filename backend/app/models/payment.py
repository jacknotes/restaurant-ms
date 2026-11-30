"""支付域：支付流水/退款（FR-4-1/2/3/6，D-6）。"""
import datetime as dt

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from ..db.base import Base, StoreScopeMixin, TimestampMixin

PAYMENT_CHANNELS = ("cash", "wechat", "alipay")


class Payment(Base, StoreScopeMixin, TimestampMixin):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(Integer, ForeignKey("orders.id"), nullable=False, index=True)
    channel: Mapped[str] = mapped_column(String(16), nullable=False)
    amount_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # D-6 掉单补偿锚点：渠道流水号唯一
    channel_txn_no: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    paid_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Refund(Base, StoreScopeMixin, TimestampMixin):
    __tablename__ = "refunds"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    order_id: Mapped[int] = mapped_column(Integer, ForeignKey("orders.id"), nullable=False, index=True)
    amount_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reason: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    approver_id: Mapped[int] = mapped_column(Integer, nullable=False)  # 店长（FR-4-3）
    refunded_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
