import json
from datetime import UTC, datetime, timedelta

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import Client, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from journal.models import SymptomEntry


@override_settings(TIME_ZONE="UTC")
class EntryViewTests(TestCase):
    valid_data = {
        "symptom_name": "Sample nausea",
        "severity": "6",
        "recorded_at": "2026-01-16T09:30:00",
        "notes": "A fictional new observation.",
    }

    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_user(username="demo-owner")
        cls.other_owner = get_user_model().objects.create_user(
            username="other-demo-user"
        )
        cls.older = SymptomEntry.objects.create(
            owner=cls.owner,
            symptom_name="Sample fatigue",
            severity=3,
            recorded_at=datetime(2026, 1, 5, 9, tzinfo=UTC),
        )
        cls.recent = SymptomEntry.objects.create(
            owner=cls.owner,
            symptom_name="Sample headache",
            severity=5,
            recorded_at=datetime(2026, 1, 15, 9, 30, tzinfo=UTC),
            notes="A fictional existing note.",
        )
        cls.other_entry = SymptomEntry.objects.create(
            owner=cls.other_owner,
            symptom_name="Another user's sample observation",
            severity=8,
            recorded_at=datetime(2026, 1, 15, 12, tzinfo=UTC),
            notes="Another user's fictional note.",
        )

    def setUp(self):
        self.client.force_login(self.owner)

    def test_all_entry_pages_and_mutations_require_login(self):
        self.client.logout()
        urls = [
            reverse("journal:entry_list"),
            reverse("journal:entry_create"),
            reverse("journal:entry_edit", args=[self.recent.pk]),
            reverse("journal:entry_delete", args=[self.recent.pk]),
        ]
        for url in urls:
            for method in ("get", "post"):
                with self.subTest(url=url, method=method):
                    response = getattr(self.client, method)(url, self.valid_data)

                    self.assertEqual(response.status_code, 302)
                    self.assertTrue(
                        response.url.startswith(reverse("journal:login") + "?next=")
                    )
        self.assertEqual(SymptomEntry.objects.count(), 3)

    def test_history_shows_only_owned_entries_in_reverse_recorded_order(self):
        response = self.client.get(reverse("journal:entry_list"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(list(response.context["page_obj"]), [self.recent, self.older])
        self.assertContains(response, "Severity 5/10")
        self.assertNotContains(response, self.other_entry.symptom_name)
        self.assertNotContains(response, self.other_entry.notes)
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_history_ignores_attempts_to_select_another_owner(self):
        response = self.client.get(
            reverse("journal:entry_list"), {"owner": self.other_owner.pk}
        )

        self.assertEqual(list(response.context["page_obj"]), [self.recent, self.older])
        self.assertNotContains(response, self.other_entry.symptom_name)

    def test_history_escapes_symptom_names_and_notes(self):
        self.recent.symptom_name = '<script>alert("name")</script>'
        self.recent.notes = '<img src=x onerror=alert("notes")>\nSecond line'
        self.recent.save()

        response = self.client.get(reverse("journal:entry_list"))

        self.assertContains(response, "&lt;script&gt;")
        self.assertContains(response, "&lt;img")
        self.assertContains(response, "<br>Second line")
        self.assertNotContains(response, '<script>alert("name")</script>')
        self.assertNotContains(response, '<img src=x onerror=alert("notes")>')

    def test_history_has_a_useful_empty_state(self):
        self.client.force_login(self.other_owner)
        self.other_entry.delete()

        response = self.client.get(reverse("journal:entry_list"))

        self.assertContains(response, "No entries yet")
        self.assertContains(response, "Add your first entry")

    def test_filtered_history_has_a_distinct_empty_state(self):
        response = self.client.get(
            reverse("journal:entry_list"), {"start_date": "2027-01-01"}
        )

        self.assertContains(response, "No entries in this date range")
        self.assertNotContains(response, "No entries yet")

    def test_date_filters_include_the_entire_end_day(self):
        start = SymptomEntry.objects.create(
            owner=self.owner,
            symptom_name="Sample at midnight",
            severity=1,
            recorded_at=datetime(2026, 1, 15, tzinfo=UTC),
        )
        end = SymptomEntry.objects.create(
            owner=self.owner,
            symptom_name="Sample at day end",
            severity=10,
            recorded_at=datetime(2026, 1, 15, 23, 59, 59, 999999, tzinfo=UTC),
        )
        SymptomEntry.objects.create(
            owner=self.owner,
            symptom_name="Sample next day",
            severity=5,
            recorded_at=datetime(2026, 1, 16, tzinfo=UTC),
        )

        response = self.client.get(
            reverse("journal:entry_list"),
            {"start_date": "2026-01-15", "end_date": "2026-01-15"},
        )

        self.assertEqual(list(response.context["page_obj"]), [end, self.recent, start])

    def test_one_sided_date_filters_work(self):
        for filters, expected in (
            ({"start_date": "2026-01-15"}, [self.recent]),
            ({"end_date": "2026-01-05"}, [self.older]),
        ):
            with self.subTest(filters=filters):
                response = self.client.get(reverse("journal:entry_list"), filters)

                self.assertEqual(list(response.context["page_obj"]), expected)

    def test_date_filter_uses_local_calendar_days(self):
        before_midnight = SymptomEntry.objects.create(
            owner=self.owner,
            symptom_name="Sample previous local day",
            severity=5,
            recorded_at=datetime(2026, 1, 14, 21, 59, 59, tzinfo=UTC),
        )
        at_midnight = SymptomEntry.objects.create(
            owner=self.owner,
            symptom_name="Sample local midnight",
            severity=5,
            recorded_at=datetime(2026, 1, 14, 22, tzinfo=UTC),
        )
        with timezone.override("Europe/Athens"):
            response = self.client.get(
                reverse("journal:entry_list"),
                {"start_date": "2026-01-15", "end_date": "2026-01-15"},
            )

        self.assertIn(at_midnight, list(response.context["page_obj"]))
        self.assertNotIn(before_midnight, list(response.context["page_obj"]))
        self.assertContains(response, "Europe/Athens")

    def test_invalid_filters_show_errors_without_returning_unfiltered_entries(self):
        for filters in (
            {"start_date": "not-a-date"},
            {"start_date": "2026-01-20", "end_date": "2026-01-01"},
            {"end_date": "9999-12-31"},
        ):
            with self.subTest(filters=filters):
                response = self.client.get(reverse("journal:entry_list"), filters)

                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context["filter_form"].errors)
                self.assertEqual(list(response.context["page_obj"]), [])
                self.assertContains(response, "Correct the date filters")
                self.assertNotContains(response, self.recent.notes)

    def test_pagination_preserves_filters_and_stays_within_the_current_owner(self):
        SymptomEntry.objects.bulk_create(
            [
                SymptomEntry(
                    owner=self.owner,
                    symptom_name=f"Sample observation {index}",
                    severity=5,
                    recorded_at=datetime(2026, 1, 15, 10, tzinfo=UTC)
                    + timedelta(seconds=index),
                )
                for index in range(20)
            ]
        )
        filters = {"start_date": "2026-01-15", "end_date": "2026-01-15"}
        response = self.client.get(reverse("journal:entry_list"), filters)

        self.assertEqual(len(response.context["page_obj"]), 20)
        self.assertEqual(response.context["page_obj"].paginator.count, 21)
        self.assertContains(
            response, "?start_date=2026-01-15&amp;end_date=2026-01-15&amp;page=2"
        )

        response = self.client.get(
            reverse("journal:entry_list"), filters | {"page": "2"}
        )
        self.assertEqual(list(response.context["page_obj"]), [self.recent])
        self.assertNotContains(response, self.other_entry.symptom_name)

    def test_invalid_page_numbers_are_handled_gracefully(self):
        for page in ("not-a-number", "-1", "999999"):
            with self.subTest(page=page):
                response = self.client.get(
                    reverse("journal:entry_list"), {"page": page}
                )

                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.context["page_obj"].number, 1)

    def test_history_does_not_add_queries_for_each_entry(self):
        with CaptureQueriesContext(connection) as small_history:
            self.client.get(reverse("journal:entry_list"))
        SymptomEntry.objects.bulk_create(
            [
                SymptomEntry(
                    owner=self.owner, symptom_name="Sample fatigue", severity=5
                )
                for _ in range(18)
            ]
        )

        with CaptureQueriesContext(connection) as larger_history:
            self.client.get(reverse("journal:entry_list"))

        self.assertEqual(len(small_history), len(larger_history))
        self.assertLessEqual(len(larger_history), 5)

    def test_chart_contains_only_owned_observations_in_chronological_order(self):
        response = self.client.get(reverse("journal:entry_list"))

        self.assertEqual(response.context["trend_entries"], [self.older, self.recent])
        self.assertEqual(
            response.context["trend_data"],
            [
                {
                    "x": int(entry.recorded_at.timestamp() * 1000),
                    "y": entry.severity,
                    "symptom": entry.symptom_name,
                }
                for entry in (self.older, self.recent)
            ],
        )
        self.assertNotContains(response, self.other_entry.symptom_name)
        self.assertNotContains(response, self.other_entry.notes)

    def test_chart_uses_the_history_date_filters(self):
        response = self.client.get(
            reverse("journal:entry_list"), {"end_date": "2026-01-05"}
        )

        self.assertEqual(response.context["trend_entries"], [self.older])
        self.assertContains(response, "View chart data (1 observation)")
        self.assertNotContains(response, self.recent.symptom_name)

    def test_chart_does_not_change_when_history_page_changes(self):
        SymptomEntry.objects.bulk_create(
            [
                SymptomEntry(
                    owner=self.owner,
                    symptom_name="Sample chart observation",
                    severity=5,
                    recorded_at=datetime(2026, 1, 16, tzinfo=UTC)
                    + timedelta(hours=index),
                )
                for index in range(25)
            ]
        )
        first_page = self.client.get(reverse("journal:entry_list"))
        second_page = self.client.get(reverse("journal:entry_list"), {"page": "2"})

        first_points = first_page.context["trend_entries"]
        second_points = second_page.context["trend_entries"]
        self.assertEqual(len(first_points), 27)
        self.assertEqual(
            [entry.pk for entry in first_points],
            [entry.pk for entry in second_points],
        )
        self.assertNotEqual(
            list(first_page.context["page_obj"]), list(second_page.context["page_obj"])
        )

    def test_chart_limits_to_latest_100_observations_and_discloses_the_limit(self):
        entries = SymptomEntry.objects.bulk_create(
            [
                SymptomEntry(
                    owner=self.owner,
                    symptom_name=f"Sample chart observation {index}",
                    severity=5,
                    recorded_at=datetime(2026, 2, 1, tzinfo=UTC)
                    + timedelta(hours=index),
                )
                for index in range(101)
            ]
        )

        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(reverse("journal:entry_list"))

        points = response.context["trend_entries"]
        self.assertEqual([entry.pk for entry in points], [e.pk for e in entries[1:]])
        self.assertContains(response, "Showing the latest 100 of 103 observations")
        self.assertEqual(response.context["page_obj"].paginator.count, 103)
        self.assertLessEqual(len(queries), 5)

    def test_empty_or_invalid_ranges_have_no_chart(self):
        for filters in (
            {"start_date": "2027-01-01"},
            {"start_date": "invalid"},
        ):
            with self.subTest(filters=filters):
                response = self.client.get(reverse("journal:entry_list"), filters)

                self.assertEqual(response.context["trend_entries"], [])
                self.assertEqual(response.context["trend_data"], [])
                self.assertNotContains(response, "Severity over time")
                self.assertNotContains(response, "View chart data")
                self.assertNotContains(response, "chart.umd.min.js")

        self.owner.symptom_entries.all().delete()
        response = self.client.get(reverse("journal:entry_list"))
        self.assertEqual(response.context["trend_entries"], [])
        self.assertNotContains(response, "Severity over time")

    def test_chart_has_an_accessible_name_and_a_table_without_javascript(self):
        response = self.client.get(reverse("journal:entry_list"))

        self.assertContains(response, 'role="img"')
        self.assertContains(
            response,
            'aria-labelledby="trend-heading" aria-describedby="trend-description"',
        )
        self.assertContains(response, '<details id="trend-table" class="mt-3" open>')
        self.assertContains(
            response, "The chart is unavailable. View the chart data below."
        )
        self.assertContains(response, "View chart data (2 observations)")
        self.assertContains(response, "Chart observations, oldest first.")
        self.assertContains(response, '<th scope="col">', count=3)
        self.assertContains(response, "Severity runs from 1 (lowest) to 10 (highest)")
        self.assertContains(response, 'id="severity-data" type="application/json"')
        self.assertContains(response, "chart.js@4.5.1/dist/chart.umd.min.js")
        self.assertContains(response, "/static/js/trend.js")

    def test_chart_escapes_names_in_json_and_table_cells(self):
        self.recent.symptom_name = '</script><script>alert("sample")</script>&'
        self.recent.save()

        response = self.client.get(reverse("journal:entry_list"))

        self.assertContains(response, "&lt;/script&gt;&lt;script&gt;")
        self.assertContains(response, r"\u003C/script\u003E")
        self.assertContains(response, r"\u0026")
        self.assertNotContains(response, '<script>alert("sample")</script>')

        serialized = (
            response.content.decode()
            .split('<script id="severity-data" type="application/json">', 1)[1]
            .split("</script>", 1)[0]
        )
        payload = json.loads(serialized)
        self.assertEqual(payload[-1]["symptom"], self.recent.symptom_name)
        self.assertEqual(set(payload[-1]), {"x", "y", "symptom"})

    def test_chart_labels_use_the_active_timezone(self):
        with timezone.override("Europe/Athens"):
            response = self.client.get(reverse("journal:entry_list"))

        self.assertContains(response, 'data-timezone="Europe/Athens"')
        self.assertContains(response, "15 Jan 2026, 11:30:00")
        self.assertEqual(
            response.context["trend_data"][-1]["x"],
            int(self.recent.recorded_at.timestamp() * 1000),
        )

    def test_create_get_renders_an_accessible_form_without_writing(self):
        response = self.client.get(reverse("journal:entry_create"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "journal/entry_form.html")
        self.assertContains(response, 'type="datetime-local"')
        self.assertContains(response, "Timezone: UTC.")
        self.assertContains(response, '<label for="id_severity"')
        self.assertContains(response, 'name="csrfmiddlewaretoken"')
        self.assertNotContains(response, 'name="owner"')
        self.assertEqual(SymptomEntry.objects.count(), 3)

    def test_create_assigns_owner_server_side_and_reports_success(self):
        response = self.client.post(
            reverse("journal:entry_create"),
            self.valid_data
            | {"owner": self.other_owner.pk, "created_at": "2000-01-01T00:00:00"},
            follow=True,
        )

        self.assertRedirects(response, reverse("journal:entry_list"))
        self.assertContains(response, "Entry added.")
        entry = SymptomEntry.objects.get(symptom_name=self.valid_data["symptom_name"])
        self.assertEqual(entry.owner_id, self.owner.pk)
        self.assertEqual(entry.severity, 6)
        self.assertEqual(entry.recorded_at, datetime(2026, 1, 16, 9, 30, tzinfo=UTC))
        self.assertGreater(entry.created_at.year, 2000)

    def test_invalid_create_preserves_input_and_does_not_write(self):
        for data in (self.valid_data | {"severity": "11"}, {}):
            with self.subTest(data=data):
                response = self.client.post(reverse("journal:entry_create"), data)

                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context["form"].errors)
                self.assertContains(response, 'aria-invalid="true"')
                self.assertEqual(SymptomEntry.objects.count(), 3)
                if data:
                    self.assertContains(response, 'value="Sample nausea"')
                    self.assertContains(response, self.valid_data["notes"])

    def test_edit_get_displays_existing_values_without_writing(self):
        response = self.client.get(reverse("journal:entry_edit", args=[self.recent.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'value="Sample headache"')
        self.assertContains(response, 'value="2026-01-15T09:30:00"')
        self.recent.refresh_from_db()
        self.assertEqual(self.recent.severity, 5)

    def test_edit_changes_allowed_fields_but_preserves_owner_and_creation_time(self):
        created_at = self.recent.created_at
        response = self.client.post(
            reverse("journal:entry_edit", args=[self.recent.pk]),
            self.valid_data | {"owner": self.other_owner.pk},
            follow=True,
        )

        self.assertRedirects(response, reverse("journal:entry_list"))
        self.assertContains(response, "Entry updated.")
        self.recent.refresh_from_db()
        self.assertEqual(self.recent.symptom_name, self.valid_data["symptom_name"])
        self.assertEqual(self.recent.severity, 6)
        self.assertEqual(self.recent.notes, self.valid_data["notes"])
        self.assertEqual(self.recent.owner_id, self.owner.pk)
        self.assertEqual(self.recent.created_at, created_at)
        self.assertEqual(
            self.recent.recorded_at, datetime(2026, 1, 16, 9, 30, tzinfo=UTC)
        )

    def test_invalid_edit_does_not_change_the_saved_entry(self):
        response = self.client.post(
            reverse("journal:entry_edit", args=[self.recent.pk]),
            self.valid_data | {"severity": "0"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("severity", response.context["form"].errors)
        self.recent.refresh_from_db()
        self.assertEqual(self.recent.symptom_name, "Sample headache")
        self.assertEqual(self.recent.severity, 5)

    def test_cross_user_edit_and_delete_return_404_without_disclosing_or_mutating(self):
        for name in ("entry_edit", "entry_delete"):
            for method in ("get", "post"):
                with self.subTest(name=name, method=method):
                    response = getattr(self.client, method)(
                        reverse(f"journal:{name}", args=[self.other_entry.pk]),
                        self.valid_data,
                    )

                    self.assertEqual(response.status_code, 404)
                    self.assertNotContains(
                        response, self.other_entry.symptom_name, status_code=404
                    )
                    self.assertNotContains(
                        response, self.other_entry.notes, status_code=404
                    )
                    self.other_entry.refresh_from_db()
                    self.assertEqual(self.other_entry.severity, 8)

    def test_missing_entries_return_404(self):
        for name in ("entry_edit", "entry_delete"):
            with self.subTest(name=name):
                response = self.client.get(reverse(f"journal:{name}", args=[999999]))

                self.assertEqual(response.status_code, 404)
                self.assertTemplateUsed(response, "404.html")

    def test_delete_get_only_shows_confirmation(self):
        response = self.client.get(
            reverse("journal:entry_delete", args=[self.recent.pk])
        )

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "journal/entry_confirm_delete.html")
        self.assertContains(response, "This cannot be undone.")
        self.assertContains(response, self.recent.symptom_name)
        self.assertContains(response, 'name="csrfmiddlewaretoken"')
        self.assertTrue(SymptomEntry.objects.filter(pk=self.recent.pk).exists())

    def test_delete_post_removes_only_the_selected_entry(self):
        response = self.client.post(
            reverse("journal:entry_delete", args=[self.recent.pk]), follow=True
        )

        self.assertRedirects(response, reverse("journal:entry_list"))
        self.assertContains(response, "Entry deleted.")
        self.assertFalse(SymptomEntry.objects.filter(pk=self.recent.pk).exists())
        self.assertTrue(SymptomEntry.objects.filter(pk=self.older.pk).exists())
        self.assertTrue(SymptomEntry.objects.filter(pk=self.other_entry.pk).exists())

    def test_unsupported_methods_cannot_modify_entries(self):
        for name, args in (
            ("entry_list", []),
            ("entry_create", []),
            ("entry_edit", [self.recent.pk]),
            ("entry_delete", [self.recent.pk]),
        ):
            for method in ("put", "delete"):
                with self.subTest(name=name, method=method):
                    response = getattr(self.client, method)(
                        reverse(f"journal:{name}", args=args), self.valid_data
                    )

                    self.assertEqual(response.status_code, 405)
        self.assertEqual(
            self.client.post(reverse("journal:entry_list")).status_code, 405
        )
        self.assertEqual(SymptomEntry.objects.count(), 3)

    def test_entry_mutations_require_csrf_tokens(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        for name, args in (
            ("entry_create", []),
            ("entry_edit", [self.recent.pk]),
            ("entry_delete", [self.recent.pk]),
        ):
            with self.subTest(name=name):
                url = reverse(f"journal:{name}", args=args)
                client.get(url)
                response = client.post(url, self.valid_data)

                self.assertEqual(response.status_code, 403)
        self.assertEqual(SymptomEntry.objects.count(), 3)
        self.recent.refresh_from_db()
        self.assertEqual(self.recent.severity, 5)

    def test_create_edit_delete_flow_with_csrf_checks_enabled(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        client.get(reverse("journal:entry_create"))
        response = client.post(
            reverse("journal:entry_create"),
            self.valid_data
            | {"csrfmiddlewaretoken": client.cookies["csrftoken"].value},
        )
        self.assertRedirects(response, reverse("journal:entry_list"))
        entry = SymptomEntry.objects.get(symptom_name=self.valid_data["symptom_name"])

        url = reverse("journal:entry_edit", args=[entry.pk])
        client.get(url)
        response = client.post(
            url,
            self.valid_data
            | {
                "severity": "9",
                "csrfmiddlewaretoken": client.cookies["csrftoken"].value,
            },
        )
        self.assertRedirects(response, reverse("journal:entry_list"))
        entry.refresh_from_db()
        self.assertEqual(entry.severity, 9)

        url = reverse("journal:entry_delete", args=[entry.pk])
        client.get(url)
        response = client.post(
            url, {"csrfmiddlewaretoken": client.cookies["csrftoken"].value}
        )
        self.assertRedirects(response, reverse("journal:entry_list"))
        self.assertFalse(SymptomEntry.objects.filter(pk=entry.pk).exists())
