"""ProcessedEvent model for strict consumer idempotency."""

from django.db import models


class ProcessedEvent(models.Model):
    """Stores processed RabbitMQ event_ids to prevent duplicate execution."""

    event_id = models.UUIDField(primary_key=True)
    event_name = models.CharField(max_length=120, db_index=True)
    tenant_id = models.UUIDField(null=True, blank=True, db_index=True)
    correlation_id = models.UUIDField(null=True, blank=True)
    processed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "processed_events"
        ordering = ["-processed_at"]
        indexes = [
            models.Index(fields=["tenant_id", "event_name"]),
        ]

    def __str__(self) -> str:
        return f"{self.event_name} ({self.event_id})"
