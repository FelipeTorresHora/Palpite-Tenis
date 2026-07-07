import datetime
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.notifications.models import DailyReportDelivery


@override_settings(TELEGRAM_BOT_TOKEN="token-123", TELEGRAM_CHAT_ID="chat-456")
class SendDailyPreviewCommandTests(TestCase):
    @patch("apps.notifications.management.commands.send_daily_preview.TelegramClient")
    @patch("apps.notifications.management.commands.send_daily_preview.ensure_predictions_for_date")
    @patch("apps.notifications.management.commands.send_daily_preview.OddsAPIService")
    def test_early_empty_attempt_is_recorded_as_skipped_without_telegram(
        self, odds_service, ensure_predictions, telegram_client
    ):
        report_date = datetime.date(2026, 7, 6)

        call_command(
            "send_daily_preview",
            "--date",
            report_date.isoformat(),
            "--attempt",
            "1",
        )

        odds_service.return_value.import_today_matches.assert_not_called()
        ensure_predictions.assert_called_once_with(report_date)
        telegram_client.assert_not_called()
        delivery = DailyReportDelivery.objects.get(
            report_date=report_date,
            report_type=DailyReportDelivery.ReportType.PREVIEW,
        )
        self.assertEqual(delivery.status, DailyReportDelivery.Status.SKIPPED)
        self.assertEqual(delivery.attempt, 1)
        self.assertFalse(delivery.final_attempt)
        self.assertEqual(delivery.summary["reason"], "no_predicted_matches")

    @patch("apps.notifications.management.commands.send_daily_preview.TelegramClient")
    @patch("apps.notifications.management.commands.send_daily_preview.ensure_predictions_for_date")
    @patch("apps.notifications.management.commands.send_daily_preview.OddsAPIService")
    def test_final_empty_attempt_sends_one_operational_message_once(
        self, odds_service, ensure_predictions, telegram_client
    ):
        report_date = datetime.date(2026, 7, 6)
        telegram_client.return_value.send_message.return_value = 101

        call_command(
            "send_daily_preview",
            "--date",
            report_date.isoformat(),
            "--attempt",
            "3",
            "--final-attempt",
        )
        call_command(
            "send_daily_preview",
            "--date",
            report_date.isoformat(),
            "--attempt",
            "3",
            "--final-attempt",
        )

        odds_service.return_value.import_today_matches.assert_not_called()
        self.assertEqual(telegram_client.return_value.send_message.call_count, 1)
        sent = DailyReportDelivery.objects.get(
            report_date=report_date,
            report_type=DailyReportDelivery.ReportType.PREVIEW,
            status=DailyReportDelivery.Status.SENT,
        )
        self.assertTrue(sent.final_attempt)
        self.assertEqual(sent.attempt, 3)
        self.assertEqual(sent.telegram_message_ids, [101])
        self.assertEqual(sent.summary["reason"], "final_no_predicted_matches")

    @patch("apps.notifications.management.commands.send_daily_preview.TelegramClient")
    @patch("apps.notifications.management.commands.send_daily_preview.ensure_predictions_for_date")
    @patch("apps.notifications.management.commands.send_daily_preview.OddsAPIService")
    def test_dry_run_prints_payload_without_delivery_record_or_telegram(
        self, odds_service, ensure_predictions, telegram_client
    ):
        report_date = datetime.date(2026, 7, 6)
        out = StringIO()

        call_command(
            "send_daily_preview",
            "--date",
            report_date.isoformat(),
            "--dry-run",
            stdout=out,
        )

        telegram_client.assert_not_called()
        self.assertIn("Dry run", out.getvalue())
        self.assertFalse(DailyReportDelivery.objects.filter(report_date=report_date).exists())

    @patch("apps.notifications.management.commands.send_daily_preview.TelegramClient")
    @patch("apps.notifications.management.commands.send_daily_preview.ensure_predictions_for_date")
    @patch("apps.notifications.management.commands.send_daily_preview.OddsAPIService")
    def test_today_report_runs_today_import_before_building_report(
        self, odds_service, ensure_predictions, telegram_client
    ):
        report_date = timezone.localdate()

        call_command(
            "send_daily_preview",
            "--date",
            report_date.isoformat(),
            "--dry-run",
        )

        odds_service.return_value.import_today_matches.assert_called_once()
        ensure_predictions.assert_called_once_with(report_date)
        telegram_client.assert_not_called()
