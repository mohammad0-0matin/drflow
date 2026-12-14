"""Structured gateway activity log store (ring buffer + optional JSONL persistence)."""

from collections import deque
from datetime import datetime, timezone
import json
from pathlib import Path
from threading import Lock
from typing import Any


class GatewayActivityLogStore:
    """Thread-safe store recording every request routed through the API Gateway."""

    def __init__(self, max_entries: int = 1000, log_file: str = "") -> None:
        self._entries: deque[dict[str, Any]] = deque(maxlen=max_entries)
        self._lock = Lock()
        self._log_file = Path(log_file) if log_file else None
        if self._log_file is not None:
            self._log_file.parent.mkdir(parents=True, exist_ok=True)

    def configure(self, *, max_entries: int = 1000, log_file: str = "") -> None:
        with self._lock:
            self._entries = deque(self._entries, maxlen=max_entries)
            self._log_file = Path(log_file) if log_file else None
            if self._log_file is not None:
                self._log_file.parent.mkdir(parents=True, exist_ok=True)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def record(
        self,
        *,
        method: str,
        path: str,
        target_service: str,
        upstream_url: str = "",
        status_code: int,
        duration_ms: float,
        correlation_id: str,
        tenant_id: str | None = None,
        actor_id: str | None = None,
        error: str | None = None,
    ) -> dict[str, Any]:
        entry = {
            "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "method": method,
            "path": path,
            "target_service": target_service,
            "upstream_url": upstream_url,
            "status_code": status_code,
            "duration_ms": round(duration_ms, 2),
            "correlation_id": correlation_id,
            "tenant_id": tenant_id,
            "actor_id": actor_id,
            "error": error,
        }
        with self._lock:
            self._entries.appendleft(entry)
            if self._log_file is not None:
                with self._log_file.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def list_entries(
        self,
        *,
        tenant_id: str | None = None,
        correlation_id: str | None = None,
        target_service: str | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._entries)

        if tenant_id:
            items = [e for e in items if e.get("tenant_id") == tenant_id]
        if correlation_id:
            items = [e for e in items if e.get("correlation_id") == correlation_id]
        if target_service:
            items = [e for e in items if e.get("target_service") == target_service]

        return items[: max(1, min(limit, 500))]


activity_store = GatewayActivityLogStore()
