from pathlib import Path

import yaml
from django.conf import settings
from django.test import SimpleTestCase


class RenderCronConfigTests(SimpleTestCase):
    def test_render_yaml_defines_daily_telegram_pipeline_crons(self):
        render_path = Path(settings.BASE_DIR) / "render.yaml"
        raw = render_path.read_text(encoding="utf-8")
        config = yaml.safe_load(raw)
        services = {service["name"]: service for service in config["services"]}

        expected = {
            "telegram-preview-retry-1": ("0 8 * * *", "python manage.py send_daily_preview --attempt 1"),
            "telegram-preview-retry-2": ("30 8 * * *", "python manage.py send_daily_preview --attempt 2"),
            "telegram-preview-final": (
                "0 9 * * *",
                "python manage.py send_daily_preview --attempt 3 --final-attempt",
            ),
            "telegram-daily-closing": ("30 23 * * *", "python manage.py send_daily_closing"),
            "telegram-silent-reconciliation": (
                "0 4 * * *",
                "python manage.py reconcile_daily_results",
            ),
        }

        for name, (schedule, command) in expected.items():
            service = services[name]
            self.assertEqual(service["type"], "cron")
            self.assertEqual(service["schedule"], schedule)
            self.assertEqual(service["startCommand"], command)
            env_vars = {env["key"]: env for env in service["envVars"]}
            self.assertFalse(env_vars["TELEGRAM_BOT_TOKEN"]["sync"])
            self.assertFalse(env_vars["TELEGRAM_CHAT_ID"]["sync"])
            self.assertEqual(env_vars["HIGH_CONFIDENCE_THRESHOLD"]["value"], "0.65")
            self.assertEqual(env_vars["VALUE_BET_EDGE_THRESHOLD"]["value"], "0.05")

        self.assertIn("BRT", raw)
        self.assertIn("UTC", raw)
