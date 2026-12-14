"""Request-scoped ContextVars for tenant_id and correlation_id propagation."""

from contextvars import ContextVar
from typing import Optional
import uuid

_current_tenant_id: ContextVar[Optional[uuid.UUID]] = ContextVar(
    "current_tenant_id", default=None
)
_current_correlation_id: ContextVar[Optional[uuid.UUID]] = ContextVar(
    "current_correlation_id", default=None
)


def set_current_tenant_id(tenant_id: Optional[uuid.UUID]):
    return _current_tenant_id.set(tenant_id)


def reset_current_tenant_id(token) -> None:
    _current_tenant_id.reset(token)


def get_current_tenant_id() -> Optional[uuid.UUID]:
    return _current_tenant_id.get()


def set_current_correlation_id(correlation_id: Optional[uuid.UUID]):
    return _current_correlation_id.set(correlation_id)


def reset_current_correlation_id(token) -> None:
    _current_correlation_id.reset(token)


def get_current_correlation_id() -> Optional[uuid.UUID]:
    return _current_correlation_id.get()
