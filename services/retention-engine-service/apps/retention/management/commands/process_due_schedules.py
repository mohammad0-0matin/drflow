"""Management command to process all due follow-up schedules and publish RabbitMQ events."""

import uuid
from django.core.management.base import BaseCommand

from apps.retention.services import process_due_schedules


class Command(BaseCommand):
    help = "Processes due FollowUpSchedules and publishes retention.reminder_due events."

    def add_arguments(self, parser):
        parser.add_argument(
            "--tenant-id",
            type=str,
            default=None,
            help="Optional UUID to process schedules only for a specific tenant.",
        )

    def handle(self, *args, **options):
        raw_tenant = options.get("tenant_id")
        tenant_id = uuid.UUID(raw_tenant) if raw_tenant else None
        result = process_due_schedules(
            tenant_id=tenant_id, raise_on_suspended=False
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Processed due schedules: queued={result['queued_count']} "
                f"cancelled_opted_out={result['cancelled_opted_out_count']} "
                f"skipped_suspended={result['skipped_suspended_count']}"
            )
        )
