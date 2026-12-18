"""Create the first workspace and the first admin account.

python manage.py anvil_setup
python manage.py anvil_setup --username admin --email admin@example.com --no-input   (uses ANVIL_ADMIN_PASSWORD)
"""

from __future__ import annotations

import getpass
import os

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.utils.text import slugify

from anvil.core.models import Membership, Role, Workspace, WorkspaceSettings


class Command(BaseCommand):
    help = "Create the first workspace and admin user (safe to run again)."

    def add_arguments(self, parser):
        parser.add_argument("--workspace", default="Demo Workspace")
        parser.add_argument("--username", default="")
        parser.add_argument("--email", default="")
        parser.add_argument("--no-input", action="store_true", help="read the password from ANVIL_ADMIN_PASSWORD")

    def handle(self, *args, **options):
        workspace, created = Workspace.objects.get_or_create(
            slug=slugify(options["workspace"])[:60] or "workspace",
            defaults={"name": options["workspace"], "description": "Created by anvil_setup"},
        )
        WorkspaceSettings.objects.get_or_create(workspace=workspace)
        self.stdout.write(("Created" if created else "Found") + f" workspace '{workspace.name}'.")

        User = get_user_model()
        if User.objects.filter(is_superuser=True).exists() and not options["username"]:
            self.stdout.write("An admin account already exists. Nothing else to do.")
            return

        username = options["username"] or self._ask("Admin username", "admin", options["no_input"])
        email = options["email"] or self._ask("Admin email (optional)", "", options["no_input"])
        if User.objects.filter(username=username).exists():
            user = User.objects.get(username=username)
            self.stdout.write(f"User '{username}' already exists; making sure it can use the workspace.")
        else:
            password = self._password(options["no_input"], username)
            user = User.objects.create_superuser(username=username, email=email, password=password)
            self.stdout.write(self.style.SUCCESS(f"Created admin user '{username}'."))
        Membership.objects.get_or_create(user=user, workspace=workspace, defaults={"role": Role.ADMIN})
        self.stdout.write(self.style.SUCCESS("Setup complete. Start the app with: python scripts/dev.py"))

    def _ask(self, label: str, default: str, no_input: bool) -> str:
        if no_input:
            return default
        answer = input(f"{label}{f' [{default}]' if default else ''}: ").strip()
        return answer or default

    def _password(self, no_input: bool, username: str) -> str:
        User = get_user_model()
        if no_input:
            password = os.environ.get("ANVIL_ADMIN_PASSWORD", "")
            if not password:
                raise CommandError("Set ANVIL_ADMIN_PASSWORD when using --no-input.")
            return password
        while True:
            first = getpass.getpass("Admin password (typing is hidden): ")
            second = getpass.getpass("Repeat the password: ")
            if first != second:
                self.stderr.write("The two passwords differ. Try again.")
                continue
            try:
                validate_password(first, User(username=username))
            except ValidationError as exc:
                self.stderr.write("Password not accepted: " + " ".join(exc.messages))
                continue
            return first
