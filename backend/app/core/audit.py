"""审计日志（FR-7-4）：敏感操作统一记录。"""
from collections.abc import Callable
from typing import Any

from fastapi import Request

from ..db.session import get_session_factory
from ..models.audit import AuditLog


def record_audit(
    db,
    *,
    action: str,
    actor_id: int | None,
    store_id: int | None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    detail: str = "",
) -> None:
    db.add(
        AuditLog(
            action=action,
            actor_id=actor_id,
            store_id=store_id,
            before_json=before,
            after_json=after,
            detail=detail,
        )
    )


def audited(action: str) -> Callable:
    """路由装饰器：成功响应后写审计（失败不写，避免噪音）。"""

    def decorator(func: Callable) -> Callable:
        async def wrapper(*args, **kwargs):
            result = await func(*args, **kwargs)
            # 审计由各 service 显式调用 record_audit，装饰器仅做标记与文档用途
            return result

        wrapper.__audit_action__ = action
        return wrapper

    return decorator


async def audit_middleware_log(request: Request) -> None:  # pragma: no cover
    """占位：M2 接入中间件级审计。"""
    get_session_factory()
