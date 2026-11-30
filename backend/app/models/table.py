"""桌台（FR-1-1/2/5）。"""
from sqlalchemy import Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..db.base import Base, StoreScopeMixin, TimestampMixin

TABLE_STATUSES = ("idle", "occupied", "cleaning")


class DiningTable(Base, StoreScopeMixin, TimestampMixin):
    __tablename__ = "tables"
    __table_args__ = (UniqueConstraint("store_id", "name", name="uq_tables_store_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(32), nullable=False)
    zone: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    capacity: Mapped[int] = mapped_column(Integer, nullable=False, default=4)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="idle")
