from django.conf import settings
from django.test import SimpleTestCase


class NotificationSettingsTests(SimpleTestCase):
    def test_daily_report_settings_have_safe_defaults(self):
        self.assertEqual(settings.HIGH_CONFIDENCE_THRESHOLD, 0.65)
        self.assertEqual(settings.VALUE_BET_EDGE_THRESHOLD, 0.05)
        self.assertEqual(settings.TELEGRAM_BOT_TOKEN, "")
        self.assertEqual(settings.TELEGRAM_CHAT_ID, "")
