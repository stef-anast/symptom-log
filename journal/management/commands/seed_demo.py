import getpass
import os
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from journal.models import SymptomEntry


class Command(BaseCommand):
    help = "Create a regular demo account with 14 fictional symptom observations."

    def add_arguments(self, parser):
        parser.add_argument("--username", default="demo")

    def handle(self, *args, **options):
        username = options["username"]
        if get_user_model().objects.filter(username__iexact=username).exists():
            self.stdout.write(f"Account '{username}' already exists; no changes made.")
            return

        password = os.environ.get("SYMPTOMLOG_DEMO_PASSWORD") or getpass.getpass(
            "Demo account password: "
        )
        form = UserCreationForm(
            {"username": username, "password1": password, "password2": password}
        )
        if not form.is_valid():
            errors = "; ".join(
                f"{field}: {error}"
                for field, messages in form.errors.items()
                for error in messages
            )
            raise CommandError(errors)

        anchor = timezone.now().replace(microsecond=0)
        symptoms = ("Sample headache", "Sample fatigue", "Sample nausea")
        severities = (3, 5, 4, 6, 2, 4, 7, 3, 5, 2, 4, 6, 3, 4)
        with transaction.atomic():
            user = form.save()
            for index, severity in enumerate(severities):
                entry = SymptomEntry(
                    owner=user,
                    symptom_name=symptoms[index % len(symptoms)],
                    severity=severity,
                    recorded_at=anchor - timedelta(days=13 - index),
                    notes="Synthetic demo data. This is a fictional observation.",
                )
                entry.full_clean()
                entry.save()

        self.stdout.write(
            self.style.SUCCESS(
                f"Created account '{username}' with 14 synthetic entries."
            )
        )
