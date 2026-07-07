import datetime
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase

from apps.notifications.models import DailyReportDelivery


class ReconcileDailyResultsCommandTests(TestCase):
    def test_default_date_is_yesterday_and_command_never_sends_telegram(self):
        today = datetime.date(2026, 7, 7)
        expected_report_date = datetime.date(2026, 7, 6)

        with (
            patch("apps.notifications.management.commands.reconcile_daily_results.timezone.localdate", return_value=today),
            patch("apps.notifications.management.commands.reconcile_daily_results.refresh_results_for_date") as refresh,
            patch("apps.notifications.telegram.TelegramClient") as telegram_client,
        ):
            refresh.return_value = (0, 2)

            call_command("reconcile_daily_results")
            call_command("reconcile_daily_results")

        refresh.assert_called_once_with(expected_report_date)
        telegram_client.assert_not_called()
        delivery = DailyReportDelivery.objects.get(
            report_date=expected_report_date,
            report_type=DailyReportDelivery.ReportType.RECONCILIATION,
        )
        self.assertEqual(delivery.status, DailyReportDelivery.Status.SENT)
        self.assertEqual(delivery.summary["updated"], 2)
