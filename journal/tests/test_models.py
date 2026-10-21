from datetime import datetime, timedelta, timezone as datetime_timezone

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from journal.models import SymptomEntry


class SymptomEntryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_user(username="demo-journal-user")

    def test_severity_boundaries_are_valid_and_persist(self):
        for severity in (1, 10):
            with self.subTest(severity=severity):
                entry = SymptomEntry(
                    owner=self.owner, symptom_name="Sample headache", severity=severity
                )

                entry.full_clean()
                entry.save()
                entry.refresh_from_db()

                self.assertEqual(entry.severity, severity)
                self.assertEqual(entry.notes, "")

    def test_model_validation_rejects_out_of_range_severity(self):
        for severity in (-1, 0, 11):
            with self.subTest(severity=severity):
                entry = SymptomEntry(
                    owner=self.owner, symptom_name="Sample headache", severity=severity
                )

                with self.assertRaises(ValidationError) as error:
                    entry.full_clean()

                self.assertIn("severity", error.exception.message_dict)

    def test_database_rejects_out_of_range_severity_without_model_validation(self):
        for severity in (-1, 0, 11):
            with self.subTest(severity=severity):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    SymptomEntry.objects.create(
                        owner=self.owner,
                        symptom_name="Sample headache",
                        severity=severity,
                    )

        self.assertFalse(SymptomEntry.objects.exists())

    def test_database_rejects_out_of_range_severity_on_update(self):
        entry = SymptomEntry.objects.create(
            owner=self.owner, symptom_name="Sample headache", severity=5
        )

        for severity in (0, 11):
            with self.subTest(severity=severity):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    SymptomEntry.objects.filter(pk=entry.pk).update(severity=severity)

        entry.refresh_from_db()
        self.assertEqual(entry.severity, 5)

    def test_model_validation_rejects_missing_required_fields(self):
        entry = SymptomEntry(symptom_name="", severity=None, recorded_at=None)

        with self.assertRaises(ValidationError) as error:
            entry.full_clean()

        self.assertEqual(
            set(error.exception.message_dict),
            {"owner", "symptom_name", "severity", "recorded_at"},
        )

    def test_model_validation_rejects_whitespace_only_symptom_name(self):
        entry = SymptomEntry(owner=self.owner, symptom_name=" \t\n ", severity=5)

        with self.assertRaises(ValidationError) as error:
            entry.full_clean()

        self.assertIn("symptom_name", error.exception.message_dict)

    def test_text_length_boundaries(self):
        entry = SymptomEntry(
            owner=self.owner,
            symptom_name="S" * 100,
            severity=5,
            notes="N" * 2000,
        )
        entry.full_clean()

        entry.symptom_name += "S"
        entry.notes += "N"

        with self.assertRaises(ValidationError) as error:
            entry.full_clean()

        self.assertEqual(set(error.exception.message_dict), {"symptom_name", "notes"})

    def test_recorded_time_defaults_to_now_for_each_entry(self):
        before = timezone.now()
        entry = SymptomEntry(
            owner=self.owner, symptom_name="Sample headache", severity=5
        )
        after = timezone.now()

        self.assertTrue(timezone.is_aware(entry.recorded_at))
        self.assertGreaterEqual(entry.recorded_at, before)
        self.assertLessEqual(entry.recorded_at, after)

    def test_recorded_time_preserves_the_instant_across_timezones(self):
        recorded_at = datetime(
            2026, 1, 15, 9, 30, tzinfo=datetime_timezone(timedelta(hours=2))
        )
        entry = SymptomEntry.objects.create(
            owner=self.owner,
            symptom_name="Sample headache",
            severity=5,
            recorded_at=recorded_at,
        )
        entry.refresh_from_db()

        self.assertTrue(timezone.is_aware(entry.recorded_at))
        self.assertEqual(entry.recorded_at, recorded_at)
        self.assertEqual(
            entry.recorded_at.astimezone(datetime_timezone.utc),
            datetime(2026, 1, 15, 7, 30, tzinfo=datetime_timezone.utc),
        )

    def test_editing_preserves_creation_time(self):
        recorded_at = timezone.now() - timedelta(days=7)
        before = timezone.now()
        entry = SymptomEntry.objects.create(
            owner=self.owner,
            symptom_name="Sample headache",
            severity=5,
            recorded_at=recorded_at,
        )
        created_at = entry.created_at
        self.assertTrue(timezone.is_aware(created_at))
        self.assertGreaterEqual(created_at, before)
        self.assertLessEqual(created_at, timezone.now())

        entry.severity = 6
        entry.save()
        entry.refresh_from_db()

        self.assertEqual(entry.created_at, created_at)
        self.assertEqual(entry.recorded_at, recorded_at)

    def test_default_order_uses_recorded_time_and_breaks_ties(self):
        recent_time = timezone.now()
        recent = SymptomEntry.objects.create(
            owner=self.owner,
            symptom_name="Sample headache",
            severity=5,
            recorded_at=recent_time,
        )
        older = SymptomEntry.objects.create(
            owner=self.owner,
            symptom_name="Sample fatigue",
            severity=4,
            recorded_at=recent_time - timedelta(days=1),
        )
        tied = SymptomEntry.objects.create(
            owner=self.owner,
            symptom_name="Sample nausea",
            severity=3,
            recorded_at=recent_time,
        )

        self.assertEqual(list(SymptomEntry.objects.all()), [tied, recent, older])

    def test_deleting_owner_cascades_only_to_their_entries(self):
        other_owner = get_user_model().objects.create_user(username="other-demo-user")
        own_entry = SymptomEntry.objects.create(
            owner=self.owner, symptom_name="Sample headache", severity=5
        )
        other_entry = SymptomEntry.objects.create(
            owner=other_owner, symptom_name="Sample fatigue", severity=4
        )

        self.owner.delete()

        self.assertFalse(SymptomEntry.objects.filter(pk=own_entry.pk).exists())
        self.assertTrue(SymptomEntry.objects.filter(pk=other_entry.pk).exists())

    def test_database_requires_an_owner(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            SymptomEntry.objects.create(symptom_name="Sample headache", severity=5)

    def test_string_representation_does_not_fetch_owner_or_include_notes(self):
        entry = SymptomEntry.objects.create(
            owner=self.owner,
            symptom_name="Sample headache",
            severity=5,
            notes="Fictional journal note.",
        )
        entry = SymptomEntry.objects.get(pk=entry.pk)

        with self.assertNumQueries(0):
            self.assertEqual(str(entry), "Sample headache (5/10)")
