"""Management command to seed a default platform_admin user for /admin panel testing."""

import os
from django.core.management.base import BaseCommand

from apps.accounts.models import User


class Command(BaseCommand):
    help = "Creates or updates a default platform admin user (is_platform_admin=True) for DrFlow."

    def add_arguments(self, parser):
        parser.add_argument(
            "--phone",
            default=os.getenv("DRFLOW_ADMIN_PHONE", "09120000000"),
            help="Phone number for platform admin",
        )
        parser.add_argument(
            "--password",
            default=os.getenv("DRFLOW_ADMIN_PASSWORD", "Admin@1234"),
            help="Password for platform admin",
        )
        parser.add_argument(
            "--name",
            default=os.getenv("DRFLOW_ADMIN_NAME", "مدیر کل DrFlow"),
            help="Full name for platform admin",
        )

    def handle(self, *args, **options):
        phone = options["phone"].strip()
        password = options["password"]
        full_name = options["name"].strip()

        user, created = User.objects.get_or_create(
            phone=phone,
            defaults={
                "full_name": full_name,
                "is_platform_admin": True,
                "is_active": True,
            },
        )
        user.is_platform_admin = True
        user.full_name = full_name or user.full_name
        user.is_active = True
        user.set_password(password)
        user.save()

        action = "Created" if created else "Updated"
        self.stdout.write(
            self.style.SUCCESS(
                f"{action} platform_admin account: phone={user.phone} id={user.id} is_platform_admin=True"
            )
        )
