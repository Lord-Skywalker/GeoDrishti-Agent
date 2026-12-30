
import json
import os
from django.contrib.auth.hashers import identify_hasher
from django.contrib.auth.models import User, Permission
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction



class Command(BaseCommand):
    help = "Create named, limited reviewers from Django password hashes on first deployment."

    @transaction.atomic
    def handle(self, **options):
        reviewers = json.loads(os.environ.get("REVIEWER_HASHES", "{}"))
        if (
            not reviewers
            and not User.objects.filter(is_staff=True, is_active=True).exists()
        ):
            raise CommandError("Configure REVIEWER_HASHES for at least one reviewer.")
        for name, encoded in reviewers.items():
            if identify_hasher(encoded).algorithm != "pbkdf2_sha256":
                raise CommandError("Use Django PBKDF2 password hashes")
            if (
                not name
                or not isinstance(encoded, str)
                or int(encoded.split("$")[1]) < 600000
            ):
                raise CommandError("Invalid reviewer name or password parameters")
            user, created = User.objects.get_or_create(
                username=name, defaults={"is_staff": True, "password": encoded}
            )
            if created:
                user.user_permissions.set(
                    Permission.objects.filter(
                        content_type__app_label="api",
                        codename__in=[
                            "view_floodreport",
                            "change_floodreport",
                            "view_fieldmodel",
                        ],
                    )
                )
