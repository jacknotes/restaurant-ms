"""KDS 路由（FR-3-5）：待制作列表 3s 轮询兼容。"""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.deps import AuthDep
from ..db.session import get_db
from ..models.order import Order, OrderItem
from ..schemas.order import KdsItemStatusIn

router = APIRouter(prefix="/api/v1/kds", tags=["kds"])


@router.get("/orders")
def kds_orders(auth: AuthDep, db: Session = Depends(get_db)):
    """按下单时间排序展示 placed/cooking 订单（FR-3-5，NFR-2 ≤5s 由轮询保证）。"""
    orders = db.scalars(
        select(Order)
        .where(Order.store_id == auth.store_id, Order.status.in_(["placed", "cooking"]))
        .order_by(Order.created_at)
    ).all()
    out = []
    for o in orders:
        items = db.scalars(
            select(OrderItem).where(
                OrderItem.order_id == o.id,
                OrderItem.status.in_(["placed", "cooking"]),
                OrderItem.parent_item_id.is_(None),
            )
        ).all()
        out.append(
            {
                "order_id": o.id,
                "seq_label": f"桌{o.table_id}" if o.table_id else (f"取餐{o.pickup_no}" if o.pickup_no else str(o.id)),
                "placed_at": o.created_at.isoformat() if o.created_at else None,
                "items": [
                    {
                        "id": i.id,
                        "name_snapshot": i.name_snapshot,
                        "quantity": i.quantity,
                        "flavor": i.flavor,
                        "note": i.note,
                        "status": i.status,
                    }
                    for i in items
                ],
            }
        )
    return out


@router.post("/items/{item_id}/status")
def update_item_status(item_id: int, body: KdsItemStatusIn, auth: AuthDep, db: Session = Depends(get_db)):
    """FR-3-5：菜品标记制作中/已出品，状态同步到服务员端（≤5s）。"""
    auth.require("kds.update")
    item = db.get(OrderItem, item_id)
    if item is None:
        from ..core.errors import NotFound

        raise NotFound("ITEM_NOT_FOUND", "明细不存在")
    order = db.get(Order, item.order_id)
    if order is None or order.store_id != auth.store_id:
        from ..core.errors import NotFound

        raise NotFound("ORDER_NOT_FOUND", "订单不存在")
    item.status = body.status
    # 全部出品后订单推进（走状态机留痕）
    siblings = db.scalars(select(OrderItem).where(OrderItem.order_id == order.id)).all()
    if all(s.status in ("served", "canceled") for s in siblings) and order.status in ("placed", "cooking"):
        order.status = "served"
        from ..models.order import OrderStatusLog

        db.add(OrderStatusLog(order_id=order.id, from_status="cooking", to_status="served", operator_id=auth.user_id))
    elif body.status == "cooking" and order.status == "placed":
        order.status = "cooking"
        from ..models.order import OrderStatusLog

        db.add(OrderStatusLog(order_id=order.id, from_status="placed", to_status="cooking", operator_id=auth.user_id))
    db.flush()
    return {"item_id": item.id, "status": item.status, "order_status": order.status}
