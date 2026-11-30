"""订单路由（FR-3-1/3/4/8）。"""
from fastapi import APIRouter, Depends, Header
from sqlalchemy.orm import Session

from ..core.deps import AuthDep
from ..db.session import get_db
from ..models.user import Store
from ..schemas.order import OrderCreateIn, OrderItemAddIn, OrderItemOut, OrderOut, StatusIn
from ..services import order_service


def _dine_type(db: Session, store_id: int) -> str:
    store = db.get(Store, store_id)
    return store.dine_type if store else "dining"


def _to_out(order) -> OrderOut:
    items = []
    for it in order.items if hasattr(order, "items") else []:
        items.append(
            OrderItemOut(
                id=it.id,
                menu_item_id=it.menu_item_id,
                name_snapshot=it.name_snapshot,
                unit_price_cents_snapshot=it.unit_price_cents_snapshot,
                quantity=it.quantity,
                line_amount_cents=it.line_amount_cents,
                flavor=it.flavor,
                note=it.note,
                parent_item_id=it.parent_item_id,
                status=it.status,
            )
        )
    return OrderOut(
        id=order.id,
        store_id=order.store_id,
        source=order.source,
        status=order.status,
        table_id=order.table_id,
        pickup_no=order.pickup_no,
        discount_cents=order.discount_cents,
        fee_cents=order.fee_cents,
        total_cents=order.total_cents,
        cancel_reason=order.cancel_reason,
        items=items,
    )


router = APIRouter(prefix="/api/v1/orders", tags=["orders"])


@router.post("", status_code=201)
def create_order(
    body: OrderCreateIn,
    auth: AuthDep,
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """FR-3-1/3-8：创建订单（幂等：同键返回首次结果）。"""
    auth.require("order.create")
    order, _replay = order_service.create_order(
        db,
        store_id=auth.store_id,
        source=body.source,
        table_id=body.table_id,
        guest_count=body.guest_count,
        raw_items=[i.model_dump() for i in body.items],
        operator_id=auth.user_id,
        idempotency_key=idempotency_key,
        dine_type=_dine_type(db, auth.store_id),
    )
    return _to_out(order)


@router.get("/{order_id}")
def get_order(order_id: int, auth: AuthDep, db: Session = Depends(get_db)):
    from ..core.errors import NotFound
    from ..models.order import Order

    order = db.get(Order, order_id)
    if order is None or order.store_id != auth.store_id:
        raise NotFound("ORDER_NOT_FOUND", "订单不存在")
    return _to_out(order)


@router.post("/{order_id}/items")
def add_items(
    order_id: int,
    body: OrderItemAddIn,
    auth: AuthDep,
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    auth.require("order.add_items")
    order = order_service.add_items(
        db,
        store_id=auth.store_id,
        order_id=order_id,
        raw_items=[i.model_dump() for i in body.items],
        operator_id=auth.user_id,
    )
    return _to_out(order)


@router.post("/{order_id}/items/{item_id}/cancel")
def cancel_item(order_id: int, item_id: int, auth: AuthDep, db: Session = Depends(get_db)):
    auth.require("order.cancel_item")
    order_service.cancel_item(
        db,
        store_id=auth.store_id,
        order_id=order_id,
        item_id=item_id,
        operator_id=auth.user_id,
        operator_role=auth.role,
    )
    return {"canceled": item_id}


@router.post("/{order_id}/status")
def update_status(order_id: int, body: StatusIn, auth: AuthDep, db: Session = Depends(get_db)):
    """FR-3-4：白名单状态流转，非法跳转 409。"""
    auth.require("order.update_status")
    order = order_service.update_status(
        db, store_id=auth.store_id, order_id=order_id, to_status=body.to_status, operator_id=auth.user_id
    )
    return _to_out(order)
