"""SQLAlchemy 公共基类与 Mixin。

约束（architecture.md D-1/D-2）：
- 金额字段一律 BigInteger（分），禁止 float；
- 所有业务表建表即带 store_id。
"""
import datetime as dt

from sqlalchemy import BigInteger, DateTime, Integer, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


class StoreScopeMixin:
    """D-2：业务表强制门店维度，接口层经 deps 注入过滤。"""

    store_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)


class MoneyColumn:
    """金额列的统一声明方式（分）。使用：amount = mapped_column(BigInteger, ...)"""
    # 仅作约定说明，不参与映射


def money_column():
    return mapped_column(BigInteger, nullable=False, default=0)
