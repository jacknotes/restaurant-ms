"""统一错误码与异常（architecture.md §6 约定）。"""
from typing import Any

from fastapi import HTTPException, status


class BizError(HTTPException):
    def __init__(self, code: str, message: str, status_code: int, detail: dict[str, Any] | None = None):
        super().__init__(status_code=status_code, detail={"code": code, "message": message, "detail": detail or {}})


class BadRequest(BizError):
    def __init__(self, code: str, message: str, detail: dict[str, Any] | None = None):
        super().__init__(code, message, status.HTTP_400_BAD_REQUEST, detail)


class Unauthorized(BizError):
    def __init__(self, code: str = "UNAUTHORIZED", message: str = "未登录或会话已失效", detail: dict[str, Any] | None = None):
        super().__init__(code, message, status.HTTP_401_UNAUTHORIZED, detail)


class Forbidden(BizError):
    def __init__(self, code: str = "FORBIDDEN", message: str = "无权执行该操作", detail: dict[str, Any] | None = None):
        super().__init__(code, message, status.HTTP_403_FORBIDDEN, detail)


class NotFound(BizError):
    def __init__(self, code: str = "NOT_FOUND", message: str = "资源不存在", detail: dict[str, Any] | None = None):
        super().__init__(code, message, status.HTTP_404_NOT_FOUND, detail)


class Conflict(BizError):
    """409 = 状态冲突（需求验收标准中的统一语义）。"""

    def __init__(self, code: str, message: str, detail: dict[str, Any] | None = None):
        super().__init__(code, message, status.HTTP_409_CONFLICT, detail)
