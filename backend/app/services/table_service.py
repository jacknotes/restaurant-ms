"""桌台服务：状态机 + 并台/转台（FR-1-1/2/5，D-3/D-10）。"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.errors import Conflict, NotFound
from ..models.order import Order
from ..models.table import DiningTable, TABLE_STATUSES

# D-3：桌台状态机白名单
TABLE_TRANSITIONS: dict[str, set[str]] = {
    "idle": {"occupied"},
    "occupied": {"cleaning"},
    "cleaning": {"idle"},
}


def get_table(db: Session, *, store_id: int, table_id: int) -> DiningTable:
    table = db.get(DiningTable, table_id)
    if table is None or table.store_id != store_id:
        raise NotFound("TABLE_NOT_FOUND", "桌台不存在")
    return table


def create_table(db: Session, *, store_id: int, name: str, zone: str, capacity: int) -> DiningTable:
    exists = db.scalar(select(DiningTable).where(DiningTable.store_id == store_id, DiningTable.name == name))
    if exists:
        raise Conflict("TABLE_NAME_EXISTS", "同名桌台已存在")
    table = DiningTable(store_id=store_id, name=name, zone=zone, capacity=capacity, status="idle")
    db.add(table)
    db.flush()
    return table


def transition(db: Session, *, table: DiningTable, to_status: str) -> DiningTable:
    if to_status not in TABLE_STATUSES:
        raise Conflict("INVALID_STATUS", f"未知桌台状态 {to_status}")
    if to_status not in TABLE_TRANSITIONS.get(table.status, set()):
        raise Conflict(
            "INVALID_TABLE_TRANSITION",
            f"桌台状态不允许 {table.status} -> {to_status}",
        )
    table.status = to_status
    db.flush()
    return table


def open_table(db: Session, *, store_id: int, table_id: int, dine_type: str) -> DiningTable:
    """开台。快餐模式直接 409（D-10：deps 分支，不进业务）。"""
    if dine_type != "dining":
        raise Conflict("FASTFOOD_MODE", "快餐模式下无桌台服务")
    table = get_table(db, store_id=store_id, table_id=table_id)
    if table.status != "idle":
        raise Conflict("TABLE_NOT_IDLE", "桌台非空闲状态")
    return transition(db, table=table, to_status="occupied")


def clean_table(db: Session, *, store_id: int, table_id: int) -> DiningTable:
    table = get_table(db, store_id=store_id, table_id=table_id)
    return transition(db, table=table, to_status="idle")


def release_table(db: Session, *, table_id: int) -> None:
    """结账成功后：occupied -> cleaning（FR-4-1）。"""
    table = db.get(DiningTable, table_id)
    if table is not None and table.status == "occupied":
        table.status = "cleaning"
        db.flush()


def transfer_table(
    db: Session, *, store_id: int, source_table_id: int, target_table_id: int, mode: str
) -> DiningTable:
    """FR-1-5 转台/并台：订单归并到目标桌，源桌释放为待清理。"""
    source = get_table(db, store_id=store_id, table_id=source_table_id)
    target = get_table(db, store_id=store_id, table_id=target_table_id)
    if source.id == target.id:
        raise Conflict("SAME_TABLE", "源桌与目标桌相同")
    if target.status != "idle" and mode == "move":
        raise Conflict("TARGET_NOT_IDLE", "转台目标桌非空闲")
    if target.status == "cleaning":
        raise Conflict("TARGET_NOT_IDLE", "目标桌待清理中")
    orders = db.scalars(
        select(Order).where(
            Order.store_id == store_id,
            Order.table_id == source.id,
            Order.status.in_(["placed", "cooking", "served"]),
        )
    ).all()
    if not orders:
        raise Conflict("NO_ACTIVE_ORDER", "源桌无进行中订单")
    for order in orders:
        order.table_id = target.id
    # 源桌释放（并台 move/merge 均释放）
    source.status = "cleaning"
    if mode == "merge" and target.status == "idle":
        target.status = "occupied"
    db.flush()
    return target


def delete_table(db: Session, *, store_id: int, table_id: int) -> None:
    table = get_table(db, store_id=store_id, table_id=table_id)
    if table.status != "idle":
        raise Conflict("TABLE_IN_USE", "桌台使用中，不可删除")
    db.delete(table)
    db.flush()
