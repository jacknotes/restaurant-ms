"""应用配置（pydantic-settings）。

隔离红线：沙箱内只允许测试凭证（见 AGENTS.md §6）。
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="", env_file=".env", extra="ignore")

    env: str = "staging"
    # 数据库：默认指向 compose 内 postgres 服务名
    database_url: str = "postgresql+psycopg://restaurant:test_only_password@postgres:5432/restaurant_ms"
    # JWT
    jwt_secret: str = "test_only_jwt_secret_not_for_production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 120
    # 业务参数（与需求验收标准对齐）
    order_pending_timeout_minutes: int = 15  # FR-3-7 超时取消
    refund_window_hours: int = 24  # FR-4-3 退款窗口
    # 外部依赖 Provider 选择（D-8/P-2：默认全部 Mock）
    payment_provider: str = "mock"
    delivery_provider: str = "mock"
    mock_externals: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
