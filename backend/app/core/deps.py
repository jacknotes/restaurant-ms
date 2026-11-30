"""RBAC：角色权限矩阵集中定义（FR-7-2）+ 鉴权依赖（D-2）。"""
from typing import Annotated, Any

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.session import get_db
from ..models.user import User
from .errors import Forbidden, Unauthorized
from .security import decode_token

bearer = HTTPBearer(auto_error=False)

# 权限矩阵：角色 -> 允许的 action（集中定义，代码中唯一事实源）
ROLE_PERMISSIONS: dict[str, set[str]] = {
    "owner": {
        "order.create", "order.add_items", "order.cancel_item", "order.update_status",
        "table.manage", "table.open", "table.clean", "table.transfer",
        "menu.manage", "checkout.execute", "discount.apply", "refund.execute",
        "shift.manage", "inventory.manage", "report.view", "staff.manage",
        "delivery.manage", "finance.manage", "audit.view", "store.configure",
        "kds.update",
    },
    "waiter": {
        "order.create", "order.add_items", "order.cancel_item", "order.update_status",
        "table.open", "table.clean", "table.transfer", "report.view", "kds.update",
    },
    "cashier": {
        "checkout.execute", "discount.apply", "order.create", "order.add_items",
        "table.open", "table.clean", "report.view",
    },
    "chef": {"kds.update", "order.update_status"},
    "purchaser": {"inventory.manage"},
    "hq": {
        "store.configure", "staff.manage", "report.view", "finance.manage",
        "delivery.manage", "audit.view", "menu.manage", "inventory.manage",
    },
}


class AuthContext:
    """请求级鉴权上下文：user + store 作用域（D-2 的唯一注入点）。"""

    def __init__(self, payload: dict[str, Any], user: User | None):
        self.user_id: int = int(payload["sub"])
        self.store_id: int = int(payload["store_id"])
        self.role: str = payload["role"]
        self.user = user

    def require(self, action: str) -> None:
        if action not in ROLE_PERMISSIONS.get(self.role, set()):
            raise Forbidden("PERMISSION_DENIED", f"角色 {self.role} 无权执行 {action}")


def get_auth(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    db: Annotated[Session, Depends(get_db)],
) -> AuthContext:
    if credentials is None:
        raise Unauthorized()
    payload = decode_token(credentials.credentials)
    user = db.get(User, int(payload["sub"]))
    if user is None or not user.enabled:
        # FR-7-3：停用账号立即失效（即使 token 未过期）
        raise Unauthorized("ACCOUNT_DISABLED", "账号已停用")
    return AuthContext(payload, user)


AuthDep = Annotated[AuthContext, Depends(get_auth)]
