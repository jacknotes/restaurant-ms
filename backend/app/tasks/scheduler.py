"""后台定时任务（D-7 超时取消 / D-6 掉单补偿）。

asyncio 轮询实现，不引入外部队列。
"""
import asyncio
import logging

from ..services.order_service import cancel_expired_pending_orders
from ..services.payment_service import recover_stuck_payments

logger = logging.getLogger("tasks")

CANCEL_SCAN_INTERVAL_SECONDS = 60
RECOVERY_SCAN_INTERVAL_SECONDS = 120


async def _cancel_loop() -> None:  # pragma: no cover — 由集成测试直接调用函数验证
    while True:
        try:
            n = cancel_expired_pending_orders()
            if n:
                logger.info("超时取消订单 %s 笔", n)
        except Exception:  # noqa: BLE001 — 后台任务不得因单次失败退出
            logger.exception("超时取消任务失败")
        await asyncio.sleep(CANCEL_SCAN_INTERVAL_SECONDS)


async def _recovery_loop() -> None:  # pragma: no cover
    while True:
        try:
            n = recover_stuck_payments()
            if n:
                logger.info("掉单补偿 %s 笔", n)
        except Exception:  # noqa: BLE001
            logger.exception("掉单补偿任务失败")
        await asyncio.sleep(RECOVERY_SCAN_INTERVAL_SECONDS)


def start_background_tasks() -> list[asyncio.Task]:
    return [asyncio.create_task(_cancel_loop()), asyncio.create_task(_recovery_loop())]


def stop_background_tasks(tasks: list[asyncio.Task]) -> None:
    for t in tasks:
        t.cancel()
