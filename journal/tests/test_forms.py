from datetime import UTC, datetime, timedelta

from django.test import TestCase, override_settings
from django.utils import timezone

from journal.forms import DateRangeForm, SymptomEntryForm
from journal.models import SymptomEntry


@override_settings(TIME_ZONE="UTC")
class SymptomEntryFormTests(TestCase):
    valid_data = {
        "symptom_name": "Sample headache",
        "severity": "5",
        "recorded_at": "2026-01-15T09:30:45",
        "notes": "A fictional observation.",
    }

    def test_valid_form_accepts_severity_boundaries_and_optional_notes(self):
        for severity in ("1", "10"):
            with self.subTest(severity=severity):
                form = SymptomEntryForm(
                    self.valid_data | {"severity": severity, "notes": ""}
                )

                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual(form.cleaned_data["severity"], int(severity))
                self.assertEqual(form.cleaned_data["notes"], "")
                self.assertEqual(
                    form.cleaned_data["recorded_at"],
                    datetime(2026, 1, 15, 9, 30, 45, tzinfo=UTC),
                )

    def test_invalid_severity_is_rejected_on_the_server(self):
        for severity in ("-1", "0", "11", "5.5", "abc", ""):
            with self.subTest(severity=severity):
                form = SymptomEntryForm(self.valid_data | {"severity": severity})

                self.assertFalse(form.is_valid())
                self.assertIn("severity", form.errors)

    def test_name_is_required_and_text_limits_are_enforced(self):
        for changes, field in (
            ({"symptom_name": " \t "}, "symptom_name"),
            ({"symptom_name": "s" * 101}, "symptom_name"),
            ({"notes": "n" * 2001}, "notes"),
        ):
            with self.subTest(field=field, changes=changes):
                form = SymptomEntryForm(self.valid_data | changes)

                self.assertFalse(form.is_valid())
                self.assertIn(field, form.errors)

    def test_empty_submission_has_required_field_errors(self):
        form = SymptomEntryForm({})

        self.assertFalse(form.is_valid())
        self.assertEqual(set(form.errors), {"symptom_name", "severity", "recorded_at"})

    def test_owner_and_creation_time_are_not_editable_fields(self):
        form = SymptomEntryForm(
            self.valid_data | {"owner": "999", "created_at": "2000-01-01T00:00:00"}
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(
            list(form.fields), ["symptom_name", "severity", "recorded_at", "notes"]
        )
        self.assertIsNone(form.instance.owner_id)
        self.assertIsNone(form.instance.created_at)

    def test_invalid_datetime_is_rejected(self):
        for value in ("", "not-a-date", "2026-02-30T10:00:00"):
            with self.subTest(value=value):
                form = SymptomEntryForm(self.valid_data | {"recorded_at": value})

                self.assertFalse(form.is_valid())
                self.assertIn("recorded_at", form.errors)

    def test_datetime_input_uses_the_active_timezone_in_both_directions(self):
        with timezone.override("Europe/Athens"):
            form = SymptomEntryForm(self.valid_data)
            self.assertTrue(form.is_valid(), form.errors)
            self.assertEqual(
                form.cleaned_data["recorded_at"].astimezone(UTC),
                datetime(2026, 1, 15, 7, 30, 45, tzinfo=UTC),
            )

            entry = SymptomEntry(
                recorded_at=datetime(2026, 1, 15, 7, 30, 45, tzinfo=UTC)
            )
            edit_form = SymptomEntryForm(instance=entry)
            self.assertIn('value="2026-01-15T09:30:45"', str(edit_form["recorded_at"]))
            self.assertIn("Europe/Athens", edit_form.fields["recorded_at"].help_text)

    def test_nonexistent_and_ambiguous_local_times_are_rejected(self):
        with timezone.override("Europe/Athens"):
            for value in ("2025-03-30T03:30:00", "2025-10-26T03:30:00"):
                with self.subTest(value=value):
                    form = SymptomEntryForm(self.valid_data | {"recorded_at": value})

                    self.assertFalse(form.is_valid())
                    self.assertIn("recorded_at", form.errors)


@override_settings(TIME_ZONE="UTC")
class DateRangeFormTests(TestCase):
    def test_empty_and_one_sided_ranges_are_valid(self):
        for data in ({}, {"start_date": "2026-01-15"}, {"end_date": "2026-01-15"}):
            with self.subTest(data=data):
                form = DateRangeForm(data)

                self.assertTrue(form.is_valid(), form.errors)
                self.assertEqual("start_at" in form.cleaned_data, "start_date" in data)
                self.assertEqual("end_before" in form.cleaned_data, "end_date" in data)

    def test_equal_dates_cover_the_whole_day(self):
        form = DateRangeForm({"start_date": "2026-01-15", "end_date": "2026-01-15"})

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(
            form.cleaned_data["start_at"], datetime(2026, 1, 15, tzinfo=UTC)
        )
        self.assertEqual(
            form.cleaned_data["end_before"], datetime(2026, 1, 16, tzinfo=UTC)
        )

    def test_reversed_range_has_a_helpful_error(self):
        form = DateRangeForm({"start_date": "2026-01-16", "end_date": "2026-01-15"})

        self.assertFalse(form.is_valid())
        self.assertIn(
            "The end date must be on or after the start date.", form.non_field_errors()
        )

    def test_invalid_dates_have_field_errors(self):
        for data, field in (
            ({"start_date": "not-a-date"}, "start_date"),
            ({"end_date": "2026-02-30"}, "end_date"),
        ):
            with self.subTest(data=data):
                form = DateRangeForm(data)

                self.assertFalse(form.is_valid())
                self.assertIn(field, form.errors)

    def test_extreme_dates_fail_validation_instead_of_overflowing(self):
        form = DateRangeForm({"end_date": "9999-12-31"})

        self.assertFalse(form.is_valid())
        self.assertIn(
            "Choose dates within the supported range.", form.non_field_errors()
        )

    def test_calendar_day_boundaries_account_for_daylight_saving_time(self):
        with timezone.override("Europe/Athens"):
            for day, expected_hours in (("2025-03-30", 23), ("2025-10-26", 25)):
                with self.subTest(day=day):
                    form = DateRangeForm({"start_date": day, "end_date": day})

                    self.assertTrue(form.is_valid(), form.errors)
                    self.assertEqual(
                        form.cleaned_data["end_before"] - form.cleaned_data["start_at"],
                        timedelta(hours=expected_hours),
                    )
