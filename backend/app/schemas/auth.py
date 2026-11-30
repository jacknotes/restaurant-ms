"""认证请求/响应模型。"""
from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    username: str
    password: str
    store_id: int = 1


class TokenOut(BaseModel):
    token: str
    role: str
    store_id: int
    expires_at: str


class UserCreateIn(BaseModel):
    username: str = Field(min_length=2, max_length=64)
    password: str = Field(min_length=6)
    role: str

    model_config = {"json_schema_extra": {"examples": [{"username": "waiter1", "password": "test_only_password", "role": "waiter"}]}}


class UserPatchIn(BaseModel):
    enabled: bool | None = None
    role: str | None = None
