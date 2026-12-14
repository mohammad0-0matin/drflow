"""Django management command to run the idempotent RabbitMQ event consumer."""

import time
import logging
from django.core.management.base import BaseCommand

from apps.events.consumer import start_consumer

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Runs the idempotent RabbitMQ event consumer for tenant-subscription-service."

    def add_arguments(self, parser):
        parser.add_argument(
            "--once",
            action="store_true",
            help="Exit immediately on connection error instead of retrying.",
        )

    def handle(self, *args, **options):
        run_once = options.get("once", False)
        while True:
            try:
                self.stdout.write(
                    self.style.SUCCESS("Starting RabbitMQ event consumer...")
                )
                start_consumer()
            except KeyboardInterrupt:
                self.stdout.write("Event consumer stopped by user.")
                break
            except Exception as exc:
                logger.warning("RabbitMQ consumer disconnected: %s", exc)
                if run_once:
                    raise
                time.sleep(5)
