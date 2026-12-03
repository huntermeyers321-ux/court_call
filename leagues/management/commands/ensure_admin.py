"""
Create the first admin account from environment variables if it doesn't exist.
Used by start.sh on Render so the app always has a login after a fresh deploy.

    ADMIN_USERNAME=rachel ADMIN_PASSWORD=... python manage.py ensure_admin
"""
import os

from django.contrib.auth.models import User
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = "Create the owner admin account from ADMIN_USERNAME / ADMIN_PASSWORD if missing."

    def handle(self, *args, **options):
        username = os.environ.get("ADMIN_USERNAME")
        password = os.environ.get("ADMIN_PASSWORD")
        if not username or not password:
            self.stdout.write("ADMIN_USERNAME / ADMIN_PASSWORD not set; skipping.")
            return
        user, created = User.objects.get_or_create(username=username, defaults={"is_staff": True, "is_superuser": True})
        if created:
            user.set_password(password)
            user.save()
            self.stdout.write(self.style.SUCCESS(f"Created admin '{username}'."))
        else:
            self.stdout.write(f"Admin '{username}' already exists.")
