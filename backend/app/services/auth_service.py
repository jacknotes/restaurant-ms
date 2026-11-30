"""门店与员工服务（FR-7-3，FR-9-1）。"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.errors import Conflict, Forbidden
from ..core.security import hash_password, verify_password
from ..models.user import Store, User
from . import record_audit


def authenticate(db: Session, *, username: str, password: str, store_id: int) -> User:
    user = db.scalar(
        select(User).where(User.store_id == store_id, User.username == username)
    )
    # 登录失败不区分"用户不存在/密码错误"（安全设计 §7）
    if user is None or not verify_password(password, user.password_hash):
        raise Forbidden("BAD_CREDENTIALS", "用户名或密码错误")
    if not user.enabled:
        raise Forbidden("ACCOUNT_DISABLED", "账号已停用")
    user.last_login_at = user.updated_at  # 简化：真实时间由 DB 侧触发器/服务端补
    return user


def create_user(
    db: Session, *, actor_store_id: int, actor_role: str,
    username: str, password: str, role: str, store_id: int | None = None,
) -> User:
    if actor_role != "owner" and actor_role != "hq":
        raise Forbidden("PERMISSION_DENIED", "仅店长/总部可管理员工")
    target_store = store_id if (store_id and actor_role == "hq") else actor_store_id
    exists = db.scalar(
        select(User).where(User.store_id == target_store, User.username == username)
    )
    if exists:
        raise Conflict("USER_EXISTS", "用户名已存在")
    user = User(
        store_id=target_store,
        username=username,
        password_hash=hash_password(password),
        role=role,
    )
    db.add(user)
    record_audit(db, action="staff.create", actor_id=None, store_id=target_store, after={"username": username, "role": role})
    return user


def update_user(db: Session, *, actor: User, user_id: int, enabled: bool | None, role: str | None) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise Forbidden("NOT_FOUND", "员工不存在")
    # FR-9-5：店长不能跨店操作
    if actor.role != "hq" and user.store_id != actor.store_id:
        raise Forbidden("CROSS_STORE_DENIED", "不能操作其他门店的员工")
    if enabled is not None:
        user.enabled = enabled
    if role is not None:
        user.role = role
    record_audit(
        db, action="staff.update", actor_id=actor.id, store_id=user.store_id,
        before={"enabled": not enabled if enabled is not None else None},
        after={"enabled": enabled, "role": role},
    )
    return user


def ensure_store(db: Session, *, name: str, dine_type: str = "dining") -> Store:
    store = Store(name=name, dine_type=dine_type)
    db.add(store)
    db.flush()
    return store
