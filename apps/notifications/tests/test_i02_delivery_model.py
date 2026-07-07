import datetime

from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.notifications.models import DailyReportDelivery


class DailyReportDeliveryModelTests(TestCase):
    def test_sent_delivery_is_unique_but_failed_and_skipped_attempts_do_not_block(self):
        report_date = datetime.date(2026, 7, 7)

        DailyReportDelivery.objects.create(
            report_date=report_date,
            report_type=DailyReportDelivery.ReportType.PREVIEW,
            status=DailyReportDelivery.Status.FAILED,
            error_message="Telegram API unavailable",
        )
        DailyReportDelivery.objects.create(
            report_date=report_date,
            report_type=DailyReportDelivery.ReportType.PREVIEW,
            status=DailyReportDelivery.Status.SKIPPED,
            summary={"reason": "no predicted matches"},
        )

        self.assertFalse(
            DailyReportDelivery.objects.sent_exists(
                report_date, DailyReportDelivery.ReportType.PREVIEW
            )
        )

        DailyReportDelivery.objects.create(
            report_date=report_date,
            report_type=DailyReportDelivery.ReportType.PREVIEW,
            status=DailyReportDelivery.Status.SENT,
            telegram_chat_id="12345",
            telegram_message_ids=[10, 11],
            payload_hash="abc123",
        )

        self.assertTrue(
            DailyReportDelivery.objects.sent_exists(
                report_date, DailyReportDelivery.ReportType.PREVIEW
            )
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                DailyReportDelivery.objects.create(
                    report_date=report_date,
                    report_type=DailyReportDelivery.ReportType.PREVIEW,
                    status=DailyReportDelivery.Status.SENT,
                    telegram_chat_id="12345",
                    telegram_message_ids=[12],
                    payload_hash="def456",
                )
