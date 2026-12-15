"""Management command to seed a default platform_admin user for /admin panel testing."""

import os
from django.core.management.base import BaseCommand

from apps.accounts.models import User


class Command(BaseCommand):
    help = "Creates or updates a default platform_admin user for DrFlow."

    def add_arguments(self, parser):
        parser.add_argument(
            "--phone",
            default=os.getenv("DRFLOW_ADMIN_PHONE", "09120000000"),
            help="Phone number for platform_admin",
        )
        parser.add_argument(
            "--password",
            default=os.getenv("DRFLOW_ADMIN_PASSWORD", "Admin@1234"),
            help="Password for platform_admin",
        )
        parser.add_argument(
            "--name",
            default=os.getenv("DRFLOW_ADMIN_NAME", "مدیر کل DrFlow"),
            help="Full name for platform_admin",
        )

    def handle(self, *args, **options):
        phone = options["phone"].strip()
        password = options["password"]
        full_name = options["name"].strip()

        user, created = User.objects.get_or_create(
            phone=phone,
            defaults={
                "full_name": full_name,
                "role": User.Role.PLATFORM_ADMIN,
                "is_active": True,
            },
        )
        user.role = User.Role.PLATFORM_ADMIN
        user.full_name = full_name or user.full_name
        user.is_active = True
        user.set_password(password)
        user.save()

        action = "Created" if created else "Updated"
        self.stdout.write(
            self.style.SUCCESS(
                f"{action} platform_admin account: phone={user.phone} id={user.id}"
            )
        )
