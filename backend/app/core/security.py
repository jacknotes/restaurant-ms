"""密码哈希与 JWT 签发/校验（FR-7-1，NFR-3）。"""
import datetime as dt
import uuid
from typing import Any

import bcrypt
import jwt

from .config import get_settings
from .errors import Unauthorized

# bcrypt 72 字节限制内的截断在 4.x 由库处理；cost=12（NFR-3）
_BCRYPT_ROUNDS = 12


def hash_password(plain: str) -> str:
    return bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt(rounds=_BCRYPT_ROUNDS)).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def create_token(user_id: int, store_id: int, role: str) -> tuple[str, dt.datetime]:
    settings = get_settings()
    expires_at = dt.datetime.now(dt.UTC) + dt.timedelta(minutes=settings.jwt_expire_minutes)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "store_id": store_id,
        "role": role,
        "jti": uuid.uuid4().hex,
        "exp": expires_at,
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, expires_at


def decode_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise Unauthorized("TOKEN_EXPIRED", "登录已过期") from exc
    except jwt.InvalidTokenError as exc:
        raise Unauthorized("TOKEN_INVALID", "无效凭证") from exc


def create_table_session(store_id: int, table_id: int) -> str:
    """顾客扫码会话（D-11）：不接微信授权，匿名会话绑定桌台。"""
    settings = get_settings()
    expires_at = dt.datetime.now(dt.UTC) + dt.timedelta(hours=12)
    payload = {
        "scope": "table_session",
        "store_id": store_id,
        "table_id": table_id,
        "jti": uuid.uuid4().hex,
        "exp": expires_at,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
