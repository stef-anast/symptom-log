from django.contrib.auth import SESSION_KEY, get_user_model
from django.test import Client, TestCase
from django.urls import reverse


class AuthenticationTests(TestCase):
    password = "Demo-river-47-paper!"
    registration_data = {
        "username": "new-demo-user",
        "password1": password,
        "password2": password,
    }

    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(
            username="demo-owner", password=cls.password
        )

    def test_registration_page_has_labeled_fields_and_password_help(self):
        response = self.client.get(reverse("journal:register"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "registration/register.html")
        self.assertContains(response, 'name="csrfmiddlewaretoken"')
        self.assertContains(response, '<label for="id_username"')
        self.assertContains(response, '<label for="id_password1"')
        self.assertContains(response, '<label for="id_password2"')
        self.assertContains(response, 'id="id_password1_helptext"')
        self.assertContains(response, 'aria-describedby="id_password1_helptext"')
        self.assertContains(response, 'autocomplete="new-password"', count=2)
        self.assertIn("no-store", response.headers["Cache-Control"])

    def test_admin_endpoints_return_404_even_for_a_superuser(self):
        superuser = get_user_model().objects.create_superuser(
            username="demo-superuser", password=self.password
        )
        for authenticated in (False, True):
            if authenticated:
                self.client.force_login(superuser)
            for path in ("/admin/", "/admin/login/", "/admin/auth/user/"):
                with self.subTest(authenticated=authenticated, path=path):
                    self.assertEqual(self.client.get(path).status_code, 404)

    def test_registration_creates_a_regular_user_with_a_hashed_password(self):
        response = self.client.post(
            reverse("journal:register"), self.registration_data, follow=True
        )

        self.assertRedirects(response, reverse("journal:login"))
        self.assertContains(response, "Account created. You can now log in.")
        user = get_user_model().objects.get(username="new-demo-user")
        self.assertTrue(user.check_password(self.password))
        self.assertNotEqual(user.password, self.password)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_registration_ignores_privilege_fields_in_post_data(self):
        response = self.client.post(
            reverse("journal:register"),
            self.registration_data | {"is_staff": "true", "is_superuser": "true"},
        )

        self.assertRedirects(response, reverse("journal:login"))
        user = get_user_model().objects.get(username="new-demo-user")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_registration_rejects_duplicate_usernames_including_case_variants(self):
        for username in ("demo-owner", "DEMO-OWNER"):
            with self.subTest(username=username):
                response = self.client.post(
                    reverse("journal:register"),
                    self.registration_data | {"username": username},
                )

                self.assertEqual(response.status_code, 200)
                self.assertIn("username", response.context["form"].errors)
                self.assertEqual(get_user_model().objects.count(), 1)

    def test_registration_rejects_invalid_usernames(self):
        for username in ("", "name with spaces", "u" * 151):
            with self.subTest(username=username):
                response = self.client.post(
                    reverse("journal:register"),
                    self.registration_data | {"username": username},
                )

                self.assertEqual(response.status_code, 200)
                self.assertIn("username", response.context["form"].errors)
                self.assertEqual(get_user_model().objects.count(), 1)

    def test_registration_rejects_weak_or_similar_passwords(self):
        for password in ("Ab1!", "password", "123456789123", "new-demo-user"):
            with self.subTest(password=password):
                response = self.client.post(
                    reverse("journal:register"),
                    self.registration_data
                    | {"password1": password, "password2": password},
                )

                self.assertEqual(response.status_code, 200)
                self.assertIn("password2", response.context["form"].errors)
                self.assertEqual(get_user_model().objects.count(), 1)

    def test_registration_rejects_mismatched_passwords_without_echoing_them(self):
        response = self.client.post(
            reverse("journal:register"),
            self.registration_data | {"password2": "Different-demo-password-73!"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertFormError(
            response.context["form"],
            "password2",
            "The two password fields didn’t match.",
        )
        self.assertContains(response, 'value="new-demo-user"')
        self.assertNotContains(response, self.password)
        self.assertNotContains(response, "Different-demo-password-73!")
        self.assertContains(response, 'id="id_password2_error"')
        self.assertContains(response, 'aria-invalid="true"')
        self.assertEqual(get_user_model().objects.count(), 1)

    def test_empty_registration_post_displays_required_field_errors(self):
        response = self.client.post(reverse("journal:register"), {})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            set(response.context["form"].errors), {"username", "password1", "password2"}
        )
        self.assertEqual(get_user_model().objects.count(), 1)

    def test_authenticated_users_cannot_register_another_account(self):
        self.client.force_login(self.user)

        for method in ("get", "post"):
            with self.subTest(method=method):
                response = getattr(self.client, method)(
                    reverse("journal:register"), self.registration_data
                )

                self.assertRedirects(response, reverse("journal:entry_list"))
                self.assertEqual(get_user_model().objects.count(), 1)
                self.assertEqual(self.client.session[SESSION_KEY], str(self.user.pk))

    def test_registration_rejects_unsupported_http_methods(self):
        for method in ("put", "delete"):
            with self.subTest(method=method):
                response = getattr(self.client, method)(reverse("journal:register"))

                self.assertEqual(response.status_code, 405)
                self.assertEqual(get_user_model().objects.count(), 1)

    def test_login_page_has_password_manager_attributes(self):
        response = self.client.get(reverse("journal:login"))

        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "registration/login.html")
        self.assertContains(response, 'autocomplete="username"')
        self.assertContains(response, 'autocomplete="current-password"')
        self.assertContains(response, 'name="csrfmiddlewaretoken"')

    def test_login_authenticates_and_redirects_to_history(self):
        response = self.client.post(
            reverse("journal:login"),
            {"username": self.user.username, "password": self.password},
        )

        self.assertRedirects(response, reverse("journal:entry_list"))
        self.assertEqual(self.client.session[SESSION_KEY], str(self.user.pk))

    def test_invalid_login_uses_generic_errors_and_keeps_password_out_of_html(self):
        errors = []
        for username in (self.user.username, "nonexistent-demo-user"):
            with self.subTest(username=username):
                response = self.client.post(
                    reverse("journal:login"),
                    {"username": username, "password": "Wrong-demo-password-91!"},
                )

                self.assertEqual(response.status_code, 200)
                errors.append(list(response.context["form"].non_field_errors()))
                self.assertTrue(errors[-1])
                self.assertNotIn(SESSION_KEY, self.client.session)
                self.assertNotContains(response, "Wrong-demo-password-91!")
                self.assertContains(response, 'role="alert"')

        self.assertEqual(errors[0], errors[1])

    def test_inactive_user_cannot_log_in(self):
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])

        response = self.client.post(
            reverse("journal:login"),
            {"username": self.user.username, "password": self.password},
        )

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].non_field_errors())
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_login_preserves_a_local_next_target_through_the_form(self):
        target = reverse("journal:entry_create") + "?from=login"
        response = self.client.get(reverse("journal:login"), {"next": target})
        self.assertContains(response, f'name="next" value="{target}"')

        response = self.client.post(
            reverse("journal:login"),
            {"username": self.user.username, "password": self.password, "next": target},
        )

        self.assertRedirects(response, target)

    def test_login_with_home_next_redirects_onward_to_history_without_a_loop(self):
        response = self.client.post(
            reverse("journal:login"),
            {
                "username": self.user.username,
                "password": self.password,
                "next": reverse("journal:home"),
            },
            follow=True,
        )

        self.assertEqual(
            response.redirect_chain,
            [(reverse("journal:home"), 302), (reverse("journal:entry_list"), 302)],
        )
        self.assertEqual(response.status_code, 200)
        self.assertTemplateUsed(response, "journal/entry_list.html")

    def test_login_rejects_external_next_targets(self):
        for target in (
            "https://untrusted.example/",
            "//untrusted.example/",
            "javascript:alert(1)",
        ):
            with self.subTest(target=target):
                self.client.logout()
                response = self.client.post(
                    reverse("journal:login"),
                    {
                        "username": self.user.username,
                        "password": self.password,
                        "next": target,
                    },
                )

                self.assertRedirects(response, reverse("journal:entry_list"))
                self.assertEqual(self.client.session[SESSION_KEY], str(self.user.pk))

    def test_logout_post_clears_authentication(self):
        self.client.force_login(self.user)

        response = self.client.post(reverse("journal:logout"))

        self.assertRedirects(response, reverse("journal:home"))
        self.assertNotIn(SESSION_KEY, self.client.session)

    def test_logout_get_does_not_end_the_session(self):
        self.client.force_login(self.user)

        response = self.client.get(reverse("journal:logout"))

        self.assertEqual(response.status_code, 405)
        self.assertEqual(self.client.session[SESSION_KEY], str(self.user.pk))

    def test_navigation_reflects_authentication_state(self):
        response = self.client.get(reverse("journal:home"))
        self.assertTemplateUsed(response, "journal/home.html")
        self.assertContains(response, f'href="{reverse("journal:register")}"')
        self.assertContains(response, f'href="{reverse("journal:login")}"')
        self.assertNotContains(response, f'action="{reverse("journal:logout")}"')

        self.client.force_login(self.user)
        response = self.client.get(reverse("journal:entry_list"))

        self.assertContains(response, self.user.username)
        self.assertContains(
            response,
            f'<form method="post" action="{reverse("journal:logout")}"',
        )
        self.assertContains(response, 'name="csrfmiddlewaretoken"')
        self.assertNotContains(response, f'href="{reverse("journal:register")}"')
        self.assertNotContains(response, f'href="{reverse("journal:login")}"')

    def test_home_redirects_authenticated_users_to_history_without_caching(self):
        self.client.force_login(self.user)

        for method in ("get", "head"):
            with self.subTest(method=method):
                response = getattr(self.client, method)(reverse("journal:home"))

                self.assertRedirects(response, reverse("journal:entry_list"))
                self.assertIn("no-store", response.headers["Cache-Control"])

    def test_registration_and_login_require_csrf_tokens(self):
        client = Client(enforce_csrf_checks=True)
        for name, data in (
            ("register", self.registration_data),
            ("login", {"username": self.user.username, "password": self.password}),
        ):
            with self.subTest(name=name):
                client.get(reverse(f"journal:{name}"))
                response = client.post(reverse(f"journal:{name}"), data)

                self.assertEqual(response.status_code, 403)
                self.assertNotIn(SESSION_KEY, client.session)
                self.assertEqual(get_user_model().objects.count(), 1)

    def test_logout_requires_a_csrf_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        client.get(reverse("journal:entry_list"))

        response = client.post(reverse("journal:logout"))

        self.assertEqual(response.status_code, 403)
        self.assertEqual(client.session[SESSION_KEY], str(self.user.pk))

    def test_register_login_logout_flow_with_csrf_checks_enabled(self):
        client = Client(enforce_csrf_checks=True)
        client.get(reverse("journal:register"))
        token = client.cookies["csrftoken"].value
        response = client.post(
            reverse("journal:register"),
            self.registration_data | {"csrfmiddlewaretoken": token},
        )
        self.assertRedirects(response, reverse("journal:login"))

        client.get(reverse("journal:login"))
        token = client.cookies["csrftoken"].value
        response = client.post(
            reverse("journal:login"),
            {
                "username": self.registration_data["username"],
                "password": self.password,
                "csrfmiddlewaretoken": token,
            },
        )
        self.assertRedirects(response, reverse("journal:entry_list"))
        user = get_user_model().objects.get(username=self.registration_data["username"])
        self.assertEqual(client.session[SESSION_KEY], str(user.pk))
        self.assertNotEqual(client.cookies["csrftoken"].value, token)

        client.get(reverse("journal:entry_list"))
        response = client.post(
            reverse("journal:logout"),
            {"csrfmiddlewaretoken": client.cookies["csrftoken"].value},
        )
        self.assertRedirects(response, reverse("journal:home"))
        self.assertNotIn(SESSION_KEY, client.session)
