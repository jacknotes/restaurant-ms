"""桌台路由（FR-1-1/2/5）。"""
from fastapi import APIRouter, Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.deps import AuthDep
from ..core.errors import NotFound
from ..db.session import get_db
from ..models.user import Store
from ..models.table import DiningTable
from ..models.order import IdempotencyKey
from ..schemas.order import TableIn, TableOut, TransferIn
from ..services import table_service

router = APIRouter(prefix="/api/v1/tables", tags=["tables"])


def _get_store_dine_type(db: Session, store_id: int) -> str:
    store = db.get(Store, store_id)
    if store is None:
        raise NotFound("STORE_NOT_FOUND", "门店不存在")
    return store.dine_type


@router.get("", response_model=list[TableOut])
def list_tables(auth: AuthDep, db: Session = Depends(get_db)):
    rows = db.scalars(select(DiningTable).where(DiningTable.store_id == auth.store_id)).all()
    return [TableOut(id=t.id, name=t.name, zone=t.zone, capacity=t.capacity, status=t.status) for t in rows]


@router.post("", response_model=TableOut, status_code=201)
def create_table(body: TableIn, auth: AuthDep, db: Session = Depends(get_db)):
    auth.require("table.manage")
    t = table_service.create_table(
        db, store_id=auth.store_id, name=body.name, zone=body.zone, capacity=body.capacity
    )
    return TableOut(id=t.id, name=t.name, zone=t.zone, capacity=t.capacity, status=t.status)


@router.delete("/{table_id}", status_code=204)
def delete_table(table_id: int, auth: AuthDep, db: Session = Depends(get_db)):
    auth.require("table.manage")
    table_service.delete_table(db, store_id=auth.store_id, table_id=table_id)


@router.post("/{table_id}/open", response_model=TableOut)
def open_table(
    table_id: int,
    auth: AuthDep,
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    auth.require("table.open")
    if idempotency_key:
        replay = db.get(IdempotencyKey, idempotency_key)
        if replay:
            tid = replay.response_snapshot.get("table_id")
            t = table_service.get_table(db, store_id=auth.store_id, table_id=tid)
            return TableOut(id=t.id, name=t.name, zone=t.zone, capacity=t.capacity, status=t.status)
    dine_type = _get_store_dine_type(db, auth.store_id)
    t = table_service.open_table(db, store_id=auth.store_id, table_id=table_id, dine_type=dine_type)
    if idempotency_key:
        db.add(IdempotencyKey(key=idempotency_key, endpoint="table.open", response_snapshot={"table_id": t.id}))
    db.flush()
    return TableOut(id=t.id, name=t.name, zone=t.zone, capacity=t.capacity, status=t.status)


@router.post("/{table_id}/clean", response_model=TableOut)
def clean_table(table_id: int, auth: AuthDep, db: Session = Depends(get_db)):
    auth.require("table.clean")
    t = table_service.clean_table(db, store_id=auth.store_id, table_id=table_id)
    return TableOut(id=t.id, name=t.name, zone=t.zone, capacity=t.capacity, status=t.status)


@router.post("/{table_id}/transfer")
def transfer(table_id: int, body: TransferIn, auth: AuthDep, db: Session = Depends(get_db)):
    auth.require("table.transfer")
    target = table_service.transfer_table(
        db,
        store_id=auth.store_id,
        source_table_id=table_id,
        target_table_id=body.target_table_id,
        mode=body.mode,
    )
    return {"target_table_id": target.id, "status": target.status}
