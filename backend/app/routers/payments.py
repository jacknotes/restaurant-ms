"""支付与回调路由（FR-4-1/2/3/6，NFR-10）。"""
from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.orm import Session

from ..core.deps import AuthDep
from ..db.session import get_db
from ..schemas.order import CheckoutIn, RefundIn
from ..services import payment_service

router = APIRouter(tags=["payments", "callbacks"])


@router.post("/api/v1/payments/checkout")
def checkout(
    body: CheckoutIn,
    auth: AuthDep,
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """FR-4-1 结账：组合支付之和必须等于应收（D-5 行锁）。"""
    auth.require("checkout.execute")
    payment = payment_service.checkout(
        db,
        store_id=auth.store_id,
        order_id=body.order_id,
        splits=body.splits,
        discount_cents=body.discount_cents,
        operator_id=auth.user_id,
        operator_role=auth.role,
    )
    return {"order_id": body.order_id, "payment_id": payment.id, "paid_cents": payment.amount_cents}


@router.post("/api/v1/payments/{order_id}/refund")
def refund(
    order_id: int,
    body: RefundIn,
    auth: AuthDep,
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """FR-4-3：店长权限，24h 窗口。"""
    auth.require("refund.execute")
    refund = payment_service.refund_order(
        db,
        store_id=auth.store_id,
        order_id=order_id,
        reason=body.reason,
        operator_id=auth.user_id,
        operator_role=auth.role,
    )
    return {"refund_id": refund.id, "amount_cents": refund.amount_cents, "order_id": order_id}


@router.post("/callbacks/payment")
async def payment_callback(request: Request, db: Session = Depends(get_db)):
    """D-6 支付回调：公开路径，验签 + 幂等（NFR-10）。"""
    payload = await request.json()
    signature = request.headers.get("X-Signature", "")
    timestamp = int(request.headers.get("X-Timestamp", "0"))
    result = payment_service.handle_payment_callback(
        db, payload=payload, signature=signature, timestamp=timestamp
    )
    return result
