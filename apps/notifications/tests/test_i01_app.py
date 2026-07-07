from django.apps import apps
from django.test import SimpleTestCase


class NotificationsAppTests(SimpleTestCase):
    def test_notifications_app_is_installed(self):
        app_config = apps.get_app_config("notifications")

        self.assertEqual(app_config.name, "apps.notifications")
