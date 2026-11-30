"""开业引导（FR-7-8）：建店→建管理员→配桌台→导菜单，幂等。"""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.security import hash_password
from ..db.session import get_db
from ..models.menu import Category, MenuItem
from ..models.table import DiningTable
from ..models.user import Store, User
from ..schemas.order import SetupIn

router = APIRouter(prefix="/api/v1/setup", tags=["system"])


@router.get("")
def progress(db: Session = Depends(get_db)) -> dict:
    stores = db.scalars(select(Store)).all()
    return {"initialized": any(s.setup_done for s in stores), "store_count": len(stores)}


@router.post("")
def run_setup(body: SetupIn, db: Session = Depends(get_db)) -> dict:
    """FR-7-8 幂等：已初始化（setup_done）直接返回，不产生重复数据。"""
    store_row = db.scalar(select(Store).where(Store.setup_done.is_(True)))
    if store_row is not None:
        return {"status": "already_initialized", "store_id": store_row.id}

    store = Store(
        name=body.store.get("name", "测试门店"),
        dine_type=body.store.get("dine_type", "dining"),
        setup_done=True,
    )
    db.add(store)
    db.flush()

    admin = body.admin_user
    db.add(
        User(
            store_id=store.id,
            username=admin.get("username", "owner"),
            password_hash=hash_password(admin.get("password", "test_only_password")),
            role="owner",
        )
    )
    for t in body.tables:
        db.add(
            DiningTable(
                store_id=store.id,
                name=t.get("name", "T1"),
                zone=t.get("zone", ""),
                capacity=t.get("capacity", 4),
            )
        )
    cat_cache: dict[str, Category] = {}
    for m in body.menu:
        cat_name = m.get("category", "默认")
        cat = cat_cache.get(cat_name)
        if cat is None:
            cat = Category(store_id=store.id, name=cat_name)
            db.add(cat)
            db.flush()
            cat_cache[cat_name] = cat
        db.add(
            MenuItem(
                store_id=store.id,
                category_id=cat.id,
                name=m["name"],
                price_cents=int(m["price_cents"]),
            )
        )
    db.flush()
    return {"status": "initialized", "store_id": store.id}
