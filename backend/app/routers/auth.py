"""认证路由（FR-7-1/3）。"""
import datetime as dt

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..core.deps import AuthDep
from ..core.errors import Forbidden
from ..core.security import create_token
from ..db.session import get_db
from ..models.user import User
from ..schemas.auth import LoginIn, TokenOut, UserCreateIn, UserPatchIn
from ..services import auth_service

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)) -> TokenOut:
    user = auth_service.authenticate(db, username=body.username, password=body.password, store_id=body.store_id)
    token, expires_at = create_token(user.id, user.store_id, user.role)
    return TokenOut(
        token=token,
        role=user.role,
        store_id=user.store_id,
        expires_at=expires_at.isoformat(),
    )


@router.get("/users")
def list_users(auth: AuthDep, db: Session = Depends(get_db)):
    auth.require("staff.manage")
    users = db.query(User).filter(User.store_id == auth.store_id).all()
    return [
        {"id": u.id, "username": u.username, "role": u.role, "enabled": u.enabled}
        for u in users
    ]


@router.post("/users", status_code=201)
def create_user(body: UserCreateIn, auth: AuthDep, db: Session = Depends(get_db)):
    user = auth_service.create_user(
        db,
        actor_store_id=auth.store_id,
        actor_role=auth.role,
        username=body.username,
        password=body.password,
        role=body.role,
    )
    return {"id": user.id, "username": user.username, "role": user.role}


@router.patch("/users/{user_id}")
def patch_user(user_id: int, body: UserPatchIn, auth: AuthDep, db: Session = Depends(get_db)):
    user = auth_service.update_user(
        db, actor=auth.user, user_id=user_id, enabled=body.enabled, role=body.role
    )
    return {"id": user.id, "enabled": user.enabled, "role": user.role}


@router.get("/me")
def me(auth: AuthDep) -> dict:
    return {"user_id": auth.user_id, "store_id": auth.store_id, "role": auth.role}
