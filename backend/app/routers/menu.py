"""菜单路由（FR-2-1/2）。"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..core.deps import AuthDep
from ..db.session import get_db
from ..schemas.order import CategoryIn, MenuItemIn, MenuItemStatusIn
from ..services import menu_service

router = APIRouter(prefix="/api/v1/menu", tags=["menu"])


@router.get("/categories")
def list_categories(auth: AuthDep, db: Session = Depends(get_db)):
    from ..models.menu import Category

    rows = db.query(Category).filter(Category.store_id == auth.store_id).all()
    return [{"id": c.id, "name": c.name} for c in rows]


@router.post("/categories", status_code=201)
def create_category(body: CategoryIn, auth: AuthDep, db: Session = Depends(get_db)):
    auth.require("menu.manage")
    cat = menu_service.create_category(db, store_id=auth.store_id, name=body.name)
    return {"id": cat.id, "name": cat.name}


@router.get("/items")
def list_items(auth: AuthDep, db: Session = Depends(get_db)):
    rows = menu_service.list_items(db, store_id=auth.store_id)
    return {
        "total": len(rows),
        "items": [
            {
                "id": i.id,
                "category_id": i.category_id,
                "name": i.name,
                "price_cents": i.price_cents,
                "image_url": i.image_url,
                "status": i.status,
                "flavor_options": i.flavor_options,
            }
            for i in rows
        ],
    }


@router.post("/items", status_code=201)
def create_item(body: MenuItemIn, auth: AuthDep, db: Session = Depends(get_db)):
    auth.require("menu.manage")
    item = menu_service.create_item(
        db,
        store_id=auth.store_id,
        name=body.name,
        category_id=body.category_id,
        price_cents=body.price_cents,
        image_url=body.image_url,
        flavor_options=body.flavor_options,
    )
    return {"id": item.id, "name": item.name, "price_cents": item.price_cents, "status": item.status}


@router.patch("/items", status_code=200)
def patch_items_status(body: MenuItemStatusIn, auth: AuthDep, db: Session = Depends(get_db)):
    """FR-2-2 售罄/停售/恢复，点餐端立即可见。"""
    auth.require("menu.manage")
    n = menu_service.update_status(db, store_id=auth.store_id, item_ids=body.item_ids, status=body.status)
    return {"updated": n, "status": body.status}
