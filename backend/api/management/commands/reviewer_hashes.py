from django.core.management.base import BaseCommand, CommandError
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from getpass import getpass
import json
import re


class Command(BaseCommand):
    help = "Create the REVIEWER_HASHES value locally. No account data is written."

    def add_arguments(self, parser):
        parser.add_argument("names", nargs="+")

    def handle(self, names, **kwargs):
        hashes = {}
        for name in names:
            if not re.fullmatch(r"[A-Za-z0-9_.-]{3,80}", name) or name in hashes:
                raise CommandError("Use distinct reviewer names, 3–80 characters")
            password = getpass(f"New password for {name}: ")
            if len(password) < 16 or password != getpass("Confirm: "):
                raise CommandError("Use at least 16 characters and match both entries")
            try:
                validate_password(password)
            except ValidationError as exc:
                raise CommandError(" ".join(exc.messages))
            hashes[name] = make_password(password)
        self.stdout.write(json.dumps(hashes))
