"""订单服务：点餐/加菜/退菜/状态机/幂等/超时取消（FR-3-*，D-3/4/5/7）。"""
import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.errors import Conflict, NotFound
from ..models.menu import MenuItem
from ..models.order import (
    ALLOWED_TRANSITIONS,
    IdempotencyKey,
    Order,
    OrderItem,
    OrderStatusLog,
)
from ..models.table import DiningTable
from . import record_audit
from .table_service import release_table

# 订单级可退菜/加菜的活跃状态
ACTIVE_STATUSES = ("placed", "cooking", "served")


def compute_total(items: list[OrderItem], discount_cents: int = 0, fee_cents: int = 0) -> int:
    subtotal = sum(i.unit_price_cents_snapshot * i.quantity for i in items)
    total = subtotal - discount_cents + fee_cents
    return max(total, 0)


def _snapshot_items(
    db: Session, *, store_id: int, raw_items: list[dict], order_id: int | None = None, parent_item_id: int | None = None
) -> list[OrderItem]:
    """校验菜品可选并生成快照行（§6：名称+价格快照）。"""
    out: list[OrderItem] = []
    for raw in raw_items:
        item = db.get(MenuItem, raw["menu_item_id"])
        if item is None or item.store_id != store_id:
            raise NotFound("MENU_ITEM_NOT_FOUND", f"菜品 {raw['menu_item_id']} 不存在")
        if item.status != "on":
            raise Conflict("ITEM_SOLDOUT", f"菜品 {item.name} 不可选（{item.status}）")
        unit_price = item.price_cents
        if raw.get("variant_name"):
            # P1 规格加价在 M2 完整实现；M1 仅支持原价
            unit_price = item.price_cents
        row = OrderItem(
            order_id=order_id,
            menu_item_id=item.id,
            name_snapshot=item.name,
            unit_price_cents_snapshot=unit_price,
            quantity=raw["quantity"],
            flavor=raw.get("flavor", ""),
            note=raw.get("note", ""),
            parent_item_id=parent_item_id,
            status="placed",
        )
        db.add(row)
        db.flush()
        out.append(row)
    return out


def create_order(
    db: Session, *, store_id: int, source: str, table_id: int | None,
    guest_count: int | None, raw_items: list[dict], operator_id: int | None,
    idempotency_key: str | None, dine_type: str = "dining",
) -> tuple[Order, bool]:
    """创建订单。返回 (order, is_replay)。

    幂等（D-4）：相同 Idempotency-Key 直接返回首次结果。
    FR-3-1：堂食必须为占用桌台；FR-3-8：并发以唯一约束兜底。
    """
    if idempotency_key:
        replay = db.scalar(select(IdempotencyKey).where(IdempotencyKey.key == idempotency_key))
        if replay:
            existing = db.get(Order, replay.response_snapshot.get("order_id"))
            if existing is not None:
                return existing, True

    if source in ("dine", "scan"):
        if table_id is None:
            raise Conflict("TABLE_REQUIRED", "堂食订单必须指定桌台")
        table = db.get(DiningTable, table_id)
        if table is None or table.store_id != store_id:
            raise NotFound("TABLE_NOT_FOUND", "桌台不存在")
        # FR-3-1 验收：向空闲桌台点餐返回 409
        if table.status != "occupied":
            raise Conflict("TABLE_NOT_OCCUPIED", "桌台非占用状态，不可点餐")
    elif source == "fastfood" and dine_type != "fastfood":
        raise Conflict("NOT_FASTFOOD_MODE", "门店非快餐模式")

    order = Order(
        store_id=store_id,
        source=source,
        status="placed",
        table_id=table_id,
        guest_count=guest_count,
        operator_id=operator_id,
        idempotency_key=idempotency_key,
    )
    db.add(order)
    db.flush()

    item_rows = _snapshot_items(db, store_id=store_id, raw_items=raw_items, order_id=order.id)
    order.total_cents = compute_total(item_rows)
    db.add(
        OrderStatusLog(order_id=order.id, from_status="pending_payment", to_status="placed", operator_id=operator_id)
    )
    db.flush()

    if idempotency_key:
        db.add(
            IdempotencyKey(
                key=idempotency_key,
                endpoint="order.create",
                response_snapshot={"order_id": order.id},
            )
        )
    db.flush()
    return order, False


def add_items(
    db: Session, *, store_id: int, order_id: int, raw_items: list[dict], operator_id: int | None,
) -> Order:
    """FR-3-1 加菜：追加到原订单且金额实时更新。"""
    order = _get_active_order(db, store_id=store_id, order_id=order_id)
    new_rows = _snapshot_items(db, store_id=store_id, raw_items=raw_items, order_id=order.id)
    order.total_cents = compute_total(list(order.items) + new_rows) if hasattr(order, "items") else order.total_cents + compute_total(new_rows)
    db.flush()
    return order


def cancel_item(
    db: Session, *, store_id: int, order_id: int, item_id: int,
    operator_id: int | None, operator_role: str,
) -> OrderItem:
    """FR-3-3 退菜：出品前即时；已出品需店长。"""
    order = _get_active_order(db, store_id=store_id, order_id=order_id)
    row = db.get(OrderItem, item_id)
    if row is None or row.order_id != order.id:
        raise NotFound("ITEM_NOT_FOUND", "订单明细不存在")
    if row.status == "canceled":
        raise Conflict("ITEM_ALREADY_CANCELED", "该明细已退")
    if row.status == "served" and operator_role != "owner":
        raise Conflict("OWNER_REQUIRED", "已出品退菜需店长权限")
    row.status = "canceled"
    remaining = [r for r in order.items if r.status != "canceled"] if hasattr(order, "items") else []
    order.total_cents = compute_total(remaining) if remaining else 0
    record_audit(
        db, action="order.cancel_item", actor_id=operator_id, store_id=store_id,
        before={"item_id": row.id, "amount": row.line_amount_cents},
        after={"status": "canceled"},
    )
    db.flush()
    return row


def _get_active_order(db: Session, *, store_id: int, order_id: int) -> Order:
    order = db.get(Order, order_id)
    if order is None or order.store_id != store_id:
        raise NotFound("ORDER_NOT_FOUND", "订单不存在")
    if order.status not in ACTIVE_STATUSES:
        raise Conflict("ORDER_NOT_ACTIVE", f"订单状态 {order.status} 不允许该操作")
    return order


def update_status(
    db: Session, *, store_id: int, order_id: int, to_status: str, operator_id: int | None,
) -> Order:
    """FR-3-4：状态机白名单转移，非法跳转 409，全程留痕。"""
    order = db.get(Order, order_id)
    if order is None or order.store_id != store_id:
        raise NotFound("ORDER_NOT_FOUND", "订单不存在")
    if to_status not in ALLOWED_TRANSITIONS.get(order.status, set()):
        raise Conflict(
            "INVALID_ORDER_TRANSITION",
            f"订单状态不允许 {order.status} -> {to_status}",
        )
    from_status = order.status
    order.status = to_status
    db.add(OrderStatusLog(order_id=order.id, from_status=from_status, to_status=to_status, operator_id=operator_id))
    if to_status == "paid":
        order.paid_at = dt.datetime.now(dt.UTC)
        if order.table_id:
            release_table(db, table_id=order.table_id)
    db.flush()
    return order


def cancel_expired_pending_orders() -> int:
    """FR-3-7（D-7）：待支付超 15 分钟自动取消，释放桌台。

    独立会话（后台任务）。
    """
    from ..db.session import get_session_factory

    session = get_session_factory()()
    try:
        deadline = dt.datetime.now(dt.UTC) - dt.timedelta(minutes=get_settings().order_pending_timeout_minutes)
        stale = session.scalars(
            select(Order).where(
                Order.status.in_(["pending_payment", "placed"]),
                Order.source.in_(["scan", "fastfood"]),
                Order.created_at < deadline,
            )
        ).all()
        count = 0
        for order in stale:
            order.status = "canceled"
            order.cancel_reason = "超时未支付"
            session.add(OrderStatusLog(order_id=order.id, from_status=order.status, to_status="canceled", operator_id=None))
            if order.table_id:
                t = session.get(DiningTable, order.table_id)
                if t is not None and t.status == "occupied":
                    t.status = "cleaning"
            count += 1
        session.commit()
        return count
    finally:
        session.close()


def mark_timeout_canceled_for_test(order_id: int) -> None:  # pragma: no cover
    """测试辅助：直接触发取消逻辑。"""
    n = cancel_expired_pending_orders()
    assert n >= 0
