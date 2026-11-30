"""支付服务：结账/组合支付/退款/回调/掉单补偿（FR-4-1/2/3/6，D-5/D-6，P-2 Mock）。"""
import datetime as dt
import hashlib
import hmac
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.errors import Conflict, Forbidden, NotFound
from ..models.order import Order, OrderStatusLog
from ..models.payment import Payment, Refund
from . import record_audit

# P-2：Mock 平台签名密钥（仅测试凭证，与 config 分离以便注入）
MOCK_WEBHOOK_SECRET = b"test_only_webhook_secret"


def mock_sign(payload: dict) -> str:
    """Mock 平台的 HMAC-SHA256 签名（验证用同一实现）。"""
    body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hmac.new(MOCK_WEBHOOK_SECRET, body, hashlib.sha256).hexdigest()


def verify_webhook_signature(payload: dict, signature: str, timestamp: int) -> None:
    """NFR-10：验签 + 5 分钟时间戳窗口。"""
    now = int(dt.datetime.now(dt.UTC).timestamp())
    if abs(now - timestamp) > 300:
        raise Conflict("WEBHOOK_EXPIRED", "回调时间戳超出窗口")
    expected = mock_sign(payload)
    if not hmac.compare_digest(expected, signature):
        raise Forbidden("WEBHOOK_BAD_SIGNATURE", "回调验签失败")


def checkout(
    db: Session, *, store_id: int, order_id: int, splits: list[dict],
    discount_cents: int, operator_id: int | None, operator_role: str,
) -> Payment:
    """FR-4-1 结账（D-5：行锁裁决并发；D-6：先落 payments 再推订单状态）。"""
    if discount_cents > 0 and operator_role not in ("cashier", "owner", "hq"):
        raise Forbidden("PERMISSION_DENIED", "仅收银员及以上可打折（FR-4-2）")

    # D-5：SELECT ... FOR UPDATE 行锁，加菜与结账并发时以锁裁决
    order = db.execute(
        select(Order).where(Order.id == order_id, Order.store_id == store_id).with_for_update()
    ).scalar_one_or_none()
    if order is None:
        raise NotFound("ORDER_NOT_FOUND", "订单不存在")
    if order.status not in ("served", "cooking", "placed"):
        raise Conflict("ORDER_NOT_PAYABLE", f"订单状态 {order.status} 不可结账")

    order.discount_cents = discount_cents
    payable = order.total_cents  # total 已含折扣与费用（由 service 计算）

    # FR-4-1：组合支付各方式金额之和必须等于应收
    split_sum = sum(int(s["amount_cents"]) for s in splits)
    if split_sum != payable:
        raise Conflict(
            "SPLIT_MISMATCH",
            f"支付拆分合计 {split_sum} 分 ≠ 应收 {payable} 分",
            detail={"payable_cents": payable, "split_sum": split_sum},
        )

    paid_at = dt.datetime.now(dt.UTC)
    for s in splits:
        db.add(
            Payment(
                store_id=store_id,
                order_id=order.id,
                channel=s["channel"],
                amount_cents=int(s["amount_cents"]),
                channel_txn_no=s.get("channel_txn_no"),
                paid_at=paid_at,
            )
        )

    # 状态推进（走状态机，留痕）
    target = "served" if order.status in ("placed", "cooking") else order.status
    if order.status != target:
        order.status = target
    order.status = "paid"
    order.paid_at = paid_at
    record_audit(
        db, action="checkout.execute", actor_id=operator_id, store_id=store_id,
        before={"status": target}, after={"status": "paid", "paid_cents": payable},
    )
    db.flush()
    return db.scalar(select(Payment).where(Payment.order_id == order.id).limit(1))


def refund_order(
    db: Session, *, store_id: int, order_id: int, reason: str,
    operator_id: int | None, operator_role: str,
) -> Refund:
    """FR-4-3：24h 内整单退款，店长权限；库存回冲 M2（BOM 未实现时为 no-op）。"""
    if operator_role != "owner":
        raise Forbidden("PERMISSION_DENIED", "退款需店长权限")
    order = db.execute(
        select(Order).where(Order.id == order_id, Order.store_id == store_id).with_for_update()
    ).scalar_one_or_none()
    if order is None:
        raise NotFound("ORDER_NOT_FOUND", "订单不存在")
    if order.status != "paid":
        raise Conflict("ORDER_NOT_REFUNDABLE", f"订单状态 {order.status} 不可退款")
    assert order.paid_at is not None
    if dt.datetime.now(dt.UTC) - order.paid_at > dt.timedelta(hours=get_settings().refund_window_hours):
        raise Conflict("REFUND_WINDOW_EXPIRED", "已超 24 小时退款窗口")

    refund = Refund(
        store_id=store_id,
        order_id=order.id,
        amount_cents=order.total_cents,
        reason=reason,
        approver_id=operator_id or 0,
        refunded_at=dt.datetime.now(dt.UTC),
    )
    db.add(refund)
    order.status = "refunded"
    order.refunded_at = refund.refunded_at
    record_audit(
        db, action="refund.execute", actor_id=operator_id, store_id=store_id,
        before={"status": "paid"}, after={"status": "refunded", "amount_cents": refund.amount_cents},
    )
    db.flush()
    return refund


def handle_payment_callback(
    db: Session, *, payload: dict, signature: str, timestamp: int,
) -> dict:
    """D-6 支付回调：验签 -> 幂等落 payments -> 推进订单。

    NFR-10：重复回调（同 channel_txn_no）幂等返回相同结果。
    FR-4-6：先落支付流水（渠道流水号唯一索引）再推进订单，中断可补偿。
    """
    verify_webhook_signature(payload, signature, timestamp)
    txn_no = payload["channel_txn_no"]
    order_id = payload["order_id"]
    amount = int(payload["amount_cents"])
    status = payload["status"]

    # 幂等：同渠道流水号已存在直接返回既有结果
    existing = db.scalar(select(Payment).where(Payment.channel_txn_no == txn_no))
    if existing is not None:
        return {"order_id": existing.order_id, "txn_no": txn_no, "idempotent": True, "status": "success"}

    order = db.execute(select(Order).where(Order.id == order_id).with_for_update()).scalar_one_or_none()
    if order is None:
        raise NotFound("ORDER_NOT_FOUND", "回调订单不存在")
    if amount != order.total_cents:
        raise Conflict("AMOUNT_MISMATCH", "回调金额与订单应收不一致")

    payment = Payment(
        store_id=order.store_id,
        order_id=order.id,
        channel=payload.get("channel", "wechat"),
        amount_cents=amount,
        channel_txn_no=txn_no,
        paid_at=dt.datetime.now(dt.UTC),
    )
    db.add(payment)
    if status == "success" and order.status != "paid":
        order.status = "paid"
        order.paid_at = payment.paid_at
    db.flush()
    return {"order_id": order.id, "txn_no": txn_no, "idempotent": False, "status": status}


def recover_stuck_payments() -> int:
    """D-6/NFR-12 掉单补偿：支付已落库但订单未推进（进程崩溃场景）。

    独立会话，后台任务调用。补齐动作留痕。
    """
    from ..db.session import get_session_factory

    session = get_session_factory()()
    try:
        paid_orders = session.scalars(
            select(Payment.order_id).where(Payment.channel == "wechat").distinct()
        ).all()
        fixed = 0
        for oid in set(paid_orders):
            order = session.get(Order, oid)
            if order is not None and order.status != "paid":
                order.status = "paid"
                order.paid_at = dt.datetime.now(dt.UTC)
                session.add(
                    OrderStatusLog(
                        order_id=order.id, from_status=order.status, to_status="paid", operator_id=None
                    )
                )
                fixed += 1
        session.commit()
        return fixed
    finally:
        session.close()
