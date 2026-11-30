"""服务层公共导出。审计实现在 app.core.audit。"""
from ..core.audit import record_audit

__all__ = ["record_audit"]
