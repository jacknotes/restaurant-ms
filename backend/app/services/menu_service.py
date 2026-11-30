"""菜单服务（FR-2-1/2）。"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.errors import Conflict, NotFound
from ..models.menu import Category, MenuItem

ITEM_STATUSES = ("on", "soldout", "off")


def create_category(db: Session, *, store_id: int, name: str) -> Category:
    exists = db.scalar(select(Category).where(Category.store_id == store_id, Category.name == name))
    if exists:
        raise Conflict("CATEGORY_EXISTS", "同名分类已存在")
    cat = Category(store_id=store_id, name=name)
    db.add(cat)
    db.flush()
    return cat


def create_item(
    db: Session, *, store_id: int, name: str, category_id: int,
    price_cents: int, image_url: str = "", flavor_options: list | None = None,
) -> MenuItem:
    cat = db.get(Category, category_id)
    if cat is None or cat.store_id != store_id:
        raise NotFound("CATEGORY_NOT_FOUND", "分类不存在")
    exists = db.scalar(
        select(MenuItem).where(
            MenuItem.store_id == store_id, MenuItem.category_id == category_id, MenuItem.name == name
        )
    )
    if exists:
        raise Conflict("ITEM_NAME_EXISTS", "同分类下重名菜品")
    if price_cents < 0:
        raise Conflict("INVALID_PRICE", "价格不能为负")
    item = MenuItem(
        store_id=store_id, name=name, category_id=category_id,
        price_cents=price_cents, image_url=image_url,
        flavor_options=flavor_options or [],
    )
    db.add(item)
    db.flush()
    return item


def update_status(db: Session, *, store_id: int, item_ids: list[int], status: str) -> int:
    """FR-2-2 售罄/停售/恢复，点餐端立即可见。"""
    if status not in ITEM_STATUSES:
        raise Conflict("INVALID_STATUS", f"未知菜品状态 {status}")
    items = db.scalars(
        select(MenuItem).where(MenuItem.store_id == store_id, MenuItem.id.in_(item_ids))
    ).all()
    for item in items:
        item.status = status
    db.flush()
    return len(items)


def list_items(db: Session, *, store_id: int, include_off: bool = True) -> list[MenuItem]:
    stmt = select(MenuItem).where(MenuItem.store_id == store_id)
    if not include_off:
        stmt = stmt.where(MenuItem.status == "on")
    return list(db.scalars(stmt.order_by(MenuItem.category_id, MenuItem.id)).all())
