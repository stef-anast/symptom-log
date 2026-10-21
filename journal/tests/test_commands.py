import os
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from journal.models import SymptomEntry


class SeedDemoTests(TestCase):
    password = "Demo-river-47-paper!"

    def test_creates_regular_user_and_valid_synthetic_entries(self):
        output = StringIO()
        with patch.dict(os.environ, {"SYMPTOMLOG_DEMO_PASSWORD": self.password}):
            call_command("seed_demo", stdout=output)

        user = get_user_model().objects.get(username="demo")
        self.assertTrue(user.check_password(self.password))
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(user.symptom_entries.count(), 14)
        for entry in user.symptom_entries.all():
            entry.full_clean()
            self.assertIn("fictional", entry.notes)
        self.assertNotIn(self.password, output.getvalue())

    def test_rerunning_does_not_duplicate_entries_or_reset_password(self):
        with patch.dict(os.environ, {"SYMPTOMLOG_DEMO_PASSWORD": self.password}):
            call_command("seed_demo", stdout=StringIO())
        original_password = get_user_model().objects.get(username="demo").password

        output = StringIO()
        with patch("journal.management.commands.seed_demo.getpass.getpass") as prompt:
            call_command("seed_demo", username="DEMO", stdout=output)

        prompt.assert_not_called()
        self.assertEqual(SymptomEntry.objects.count(), 14)
        self.assertEqual(
            get_user_model().objects.get(username="demo").password, original_password
        )
        self.assertIn("no changes made", output.getvalue())

    def test_existing_accounts_are_not_modified(self):
        existing = get_user_model().objects.create_user(username="existing-demo-user")
        password_hash = existing.password

        call_command("seed_demo", username=existing.username, stdout=StringIO())

        existing.refresh_from_db()
        self.assertEqual(existing.password, password_hash)
        self.assertFalse(existing.symptom_entries.exists())

    def test_invalid_credentials_do_not_leave_partial_data(self):
        for username, password in (
            ("bad username", self.password),
            ("demo", "password"),
        ):
            with self.subTest(username=username):
                with patch.dict(os.environ, {"SYMPTOMLOG_DEMO_PASSWORD": password}):
                    with self.assertRaises(CommandError):
                        call_command("seed_demo", username=username, stdout=StringIO())

                self.assertFalse(get_user_model().objects.exists())
                self.assertFalse(SymptomEntry.objects.exists())

    def test_prompts_for_password_when_not_provided_by_environment(self):
        with patch.dict(os.environ, {"SYMPTOMLOG_DEMO_PASSWORD": ""}):
            with patch(
                "journal.management.commands.seed_demo.getpass.getpass",
                return_value=self.password,
            ) as prompt:
                call_command("seed_demo", username="custom-demo", stdout=StringIO())

        prompt.assert_called_once()
        self.assertTrue(
            get_user_model().objects.filter(username="custom-demo").exists()
        )

    def test_entry_validation_failure_rolls_back_the_account(self):
        with patch.dict(os.environ, {"SYMPTOMLOG_DEMO_PASSWORD": self.password}):
            with patch.object(
                SymptomEntry,
                "full_clean",
                side_effect=ValidationError("Invalid sample"),
            ):
                with self.assertRaises(ValidationError):
                    call_command("seed_demo", stdout=StringIO())

        self.assertFalse(get_user_model().objects.exists())
        self.assertFalse(SymptomEntry.objects.exists())
