import json
import os
from pathlib import Path
import subprocess
import sys

from django.test import SimpleTestCase


class DeploymentSettingsTests(SimpleTestCase):
    """Import settings in fresh processes without connecting to any database."""

    def load_settings(self, **overrides):
        environment = {
            key: value
            for key, value in os.environ.items()
            if not key.startswith(("DJANGO_", "VERCEL")) and key != "DATABASE_URL"
        }
        environment.update(
            DJANGO_DEBUG="true",
            DJANGO_SECRET_KEY="local-development-test-key",
            DJANGO_ALLOWED_HOSTS="localhost",
        )
        environment.update(overrides)
        return subprocess.run(
            [
                sys.executable,
                "-c",
                "import json; from config import settings as s; "
                "print(json.dumps({'database': s.DATABASES['default'], "
                "'hosts': s.ALLOWED_HOSTS, "
                "'proxy': getattr(s, 'SECURE_PROXY_SSL_HEADER', None), "
                "'secure_cookie': s.SESSION_COOKIE_SECURE, "
                "'storage': s.STORAGES['staticfiles']['BACKEND']}, default=str))",
            ],
            cwd=Path(__file__).resolve().parents[2],
            env=environment,
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )

    def production_environment(self, **overrides):
        return {
            "DJANGO_DEBUG": "false",
            "DJANGO_SECRET_KEY": "test-only-" + "aB3!cD4@eF5#gH6$iJ7%kL8^mN9&oP0*" * 2,
            "DJANGO_ALLOWED_HOSTS": "symptomlog.example",
            **overrides,
        }

    def test_local_development_uses_sqlite_without_trusting_proxy_headers(self):
        result = self.load_settings(DJANGO_DB_PATH="local-test.sqlite3")
        self.assertEqual(result.returncode, 0, result.stderr)
        settings = json.loads(result.stdout)
        self.assertEqual(settings["database"]["ENGINE"], "django.db.backends.sqlite3")
        self.assertEqual(settings["database"]["NAME"], "local-test.sqlite3")
        self.assertIsNone(settings["proxy"])
        self.assertFalse(settings["secure_cookie"])

    def test_postgresql_url_decodes_credentials_and_supports_transaction_pooling(self):
        result = self.load_settings(
            DATABASE_URL="postgresql://demo:p%40ss%3Aword@db.example:5432/journal"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        database = json.loads(result.stdout)["database"]
        self.assertEqual(database["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(database["PASSWORD"], "p@ss:word")
        self.assertEqual(database["CONN_MAX_AGE"], 0)
        self.assertTrue(database["DISABLE_SERVER_SIDE_CURSORS"])
        self.assertEqual(database["OPTIONS"]["connect_timeout"], 10)

    def test_production_defaults_to_tls_and_preserves_stricter_tls(self):
        for suffix, expected in (
            ("", "require"),
            ("?sslmode=verify-full", "verify-full"),
        ):
            with self.subTest(sslmode=expected):
                result = self.load_settings(
                    **self.production_environment(),
                    DATABASE_URL="postgresql://demo:password@db.example/journal"
                    + suffix,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                settings = json.loads(result.stdout)
                self.assertEqual(settings["database"]["OPTIONS"]["sslmode"], expected)
                self.assertTrue(settings["secure_cookie"])
                self.assertTrue(
                    settings["storage"].endswith("ManifestStaticFilesStorage")
                )

    def test_production_rejects_unencrypted_postgresql(self):
        result = self.load_settings(
            **self.production_environment(),
            DATABASE_URL="postgresql://demo:password@db.example/journal?sslmode=disable",
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("require TLS", result.stderr)

    def test_invalid_database_urls_fail_without_exposing_credentials(self):
        for url in (
            "unknown://demo:private-password@db.example/journal",
            "sqlite:///db",
        ):
            with self.subTest(scheme=url.split(":")[0]):
                result = self.load_settings(DATABASE_URL=url)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("PostgreSQL", result.stderr)
                self.assertNotIn("private-password", result.stderr)

    def test_vercel_requires_postgresql_and_disallows_debug(self):
        result = self.load_settings(VERCEL="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must be false on Vercel", result.stderr)

        result = self.load_settings(**self.production_environment(), VERCEL="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("persistent PostgreSQL", result.stderr)

    def test_vercel_accepts_exact_deployment_host_and_recognizes_https(self):
        result = self.load_settings(
            **self.production_environment(),
            VERCEL="1",
            VERCEL_URL="symptomlog-abc123.vercel.app",
            DATABASE_URL="postgresql://demo:password@db.example/journal",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        settings = json.loads(result.stdout)
        self.assertEqual(
            settings["hosts"], ["symptomlog.example", "symptomlog-abc123.vercel.app"]
        )
        self.assertEqual(settings["proxy"], ["HTTP_X_FORWARDED_PROTO", "https"])

    def test_invalid_production_environment_fails_early(self):
        for overrides, message in (
            ({"DJANGO_DEBUG": "yes"}, "must be 'true' or 'false'"),
            ({"DJANGO_SECRET_KEY": ""}, "Set DJANGO_SECRET_KEY"),
            ({"DJANGO_SECRET_KEY": "short"}, "strong, unique"),
            ({"DJANGO_ALLOWED_HOSTS": "*"}, "explicit DJANGO_ALLOWED_HOSTS"),
            ({"DJANGO_ALLOWED_HOSTS": ""}, "explicit DJANGO_ALLOWED_HOSTS"),
        ):
            with self.subTest(setting=next(iter(overrides))):
                result = self.load_settings(**self.production_environment(**overrides))
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(message, result.stderr)
