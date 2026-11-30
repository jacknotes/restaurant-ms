"""菜单：分类/菜品/规格/套餐（FR-2-1~5）。"""
from sqlalchemy import (
    Boolean,
    ForeignKey,
    Integer,
    BigInteger,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from ..db.base import Base, StoreScopeMixin, TimestampMixin

ITEM_STATUSES = ("on", "soldout", "off")


class Category(Base, StoreScopeMixin, TimestampMixin):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(32), nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class MenuItem(Base, StoreScopeMixin, TimestampMixin):
    __tablename__ = "menu_items"
    __table_args__ = (UniqueConstraint("store_id", "category_id", "name", name="uq_menu_store_cat_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    category_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    # D-1：价格一律分为单位的整数
    price_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    image_url: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    flavor_options: Mapped[list] = mapped_column(
        __import__("sqlalchemy").JSON, nullable=False, default=list
    )
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="on")  # on|soldout|off


class MenuVariant(Base, TimestampMixin):
    __tablename__ = "menu_variants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    menu_item_id: Mapped[int] = mapped_column(Integer, ForeignKey("menu_items.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(32), nullable=False)  # 如"大份"
    price_delta_cents: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    is_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class Combo(Base, StoreScopeMixin, TimestampMixin):
    """FR-2-5 套餐主行。"""

    __tablename__ = "combos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    price_cents: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="on")


class ComboItem(Base, TimestampMixin):
    __tablename__ = "combo_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    combo_id: Mapped[int] = mapped_column(Integer, ForeignKey("combos.id"), nullable=False, index=True)
    menu_item_id: Mapped[int] = mapped_column(Integer, nullable=False)
    is_main_choice: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
