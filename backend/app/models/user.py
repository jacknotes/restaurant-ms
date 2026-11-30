"""用户与门店（FR-7-1/3，FR-9-1/2）。"""
import datetime as dt

from sqlalchemy import Boolean, DateTime, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..db.base import Base, TimestampMixin

VALID_ROLES = ("owner", "waiter", "cashier", "chef", "purchaser", "hq")


class Store(Base, TimestampMixin):
    __tablename__ = "stores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    # D-10：dine_type 只影响桌台/取餐号两个适配点
    dine_type: Mapped[str] = mapped_column(String(16), nullable=False, default="dining")  # dining|fastfood
    # FR-4-5 固定费用配置 JSONB
    fee_config: Mapped[dict] = mapped_column(
        __import__("sqlalchemy").JSON, nullable=False, default=dict
    )
    business_hours: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    # FR-7-8 开业引导完成标记（幂等锚点）
    setup_done: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class User(Base, TimestampMixin):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("store_id", "username", name="uq_users_store_username"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    store_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    username: Mapped[str] = mapped_column(String(64), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_login_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
