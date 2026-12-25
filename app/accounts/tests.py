from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

User = get_user_model()

VALID = {
    "username": "budi",
    "email": "budi@example.com",
    "password1": "Rahasia-123-xyz",
    "password2": "Rahasia-123-xyz",
}


class AuthTests(TestCase):
    def test_register_creates_user_and_logs_in(self):
        resp = self.client.post(reverse("accounts:register"), VALID)
        self.assertRedirects(resp, reverse("home"))
        self.assertTrue(User.objects.filter(username="budi").exists())
        self.assertIn("_auth_user_id", self.client.session)

    def test_duplicate_email_is_rejected_case_insensitive(self):
        User.objects.create_user("lama", email="Budi@Example.com", password="x")
        resp = self.client.post(reverse("accounts:register"), VALID)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(User.objects.count(), 1)

    def test_password_mismatch_is_rejected(self):
        data = {**VALID, "password2": "Beda-123-xyz"}
        self.client.post(reverse("accounts:register"), data)
        self.assertEqual(User.objects.count(), 0)

    def test_next_to_external_site_is_ignored(self):
        data = {**VALID, "next": "https://evil.example/"}
        resp = self.client.post(reverse("accounts:register"), data)
        self.assertRedirects(resp, reverse("home"))

    def test_logout_requires_post(self):
        user = User.objects.create_user("andi", password="x")
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("accounts:logout")).status_code, 405)
        self.client.post(reverse("accounts:logout"))
        self.assertNotIn("_auth_user_id", self.client.session)