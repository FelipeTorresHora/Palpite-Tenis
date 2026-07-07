import json
from django.test import TestCase
from django.contrib.auth.models import User
from django.urls import reverse
from django.conf import settings


class CoreEndpointsTests(TestCase):
    def setUp(self):
        self.user_password = "testpass123"
        self.user = User.objects.create_user(
            username="test@example.com",
            email="test@example.com",
            password=self.user_password
        )

    def test_landing_anonymous(self):
        resp = self.client.get(reverse("core:landing"))
        self.assertEqual(resp.status_code, 200)

    def test_landing_authenticated_redirects(self):
        self.client.login(username=self.user.username, password=self.user_password)
        resp = self.client.get(reverse("core:landing"))
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp.url.startswith(settings.LOGIN_REDIRECT_URL))

    def test_login_page(self):
        resp = self.client.get(reverse("login"))
        self.assertEqual(resp.status_code, 200)

    def test_logout(self):
        self.client.login(username=self.user.username, password=self.user_password)
        resp = self.client.post(reverse("logout"))
        self.assertEqual(resp.status_code, 302)

    def test_admin_redirects_for_anonymous(self):
        resp = self.client.get("/admin/")
        self.assertEqual(resp.status_code, 302)

    def test_register_view_creates_user(self):
        payload = {
            "name": "Novo Usuario",
            "email": "novo@example.com",
            "phone": "11999999999",
            "password": "abc12345",
        }
        resp = self.client.post(reverse("core:register"), data=payload)
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(User.objects.filter(email="novo@example.com").exists())

    def test_api_login_success(self):
        resp = self.client.post(
            reverse("core:api_login"),
            data=json.dumps({"username": self.user.username, "password": self.user_password}),
            content_type="application/json"
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json().get("success"), True)

    def test_api_login_invalid_credentials(self):
        resp = self.client.post(
            reverse("core:api_login"),
            data=json.dumps({"username": self.user.username, "password": "wrong"}),
            content_type="application/json"
        )
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.json().get("success"), False)
