import datetime
import hashlib

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.notifications.models import DailyReportDelivery
from apps.notifications.reports import build_closing_report
from apps.notifications.services import refresh_results_for_date
from apps.notifications.telegram import (
    TelegramClient,
    TelegramConfigurationError,
    TelegramDeliveryError,
)


class Command(BaseCommand):
    help = "Envia o fechamento diario de partidas ATP para o Telegram."

    def add_arguments(self, parser):
        parser.add_argument("--date", type=str, help="Data local YYYY-MM-DD. Padrao: hoje.")
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        report_date = _parse_report_date(options["date"])

        if DailyReportDelivery.objects.sent_exists(report_date, DailyReportDelivery.ReportType.CLOSING):
            self.stdout.write("Fechamento diario ja enviado para esta data.")
            return

        refresh_results_for_date(report_date)
        report = build_closing_report(report_date)

        if options["dry_run"]:
            self.stdout.write(report.text)
            return

        try:
            client = TelegramClient()
            message_ids = [client.send_message(chunk) for chunk in report.chunks]
        except (TelegramConfigurationError, TelegramDeliveryError) as exc:
            DailyReportDelivery.objects.create(
                report_date=report_date,
                report_type=DailyReportDelivery.ReportType.CLOSING,
                status=DailyReportDelivery.Status.FAILED,
                payload_hash=_payload_hash(report.chunks),
                summary=report.summary,
                error_message=str(exc),
            )
            raise CommandError(str(exc)) from exc

        DailyReportDelivery.objects.create(
            report_date=report_date,
            report_type=DailyReportDelivery.ReportType.CLOSING,
            status=DailyReportDelivery.Status.SENT,
            sent_at=timezone.now(),
            telegram_chat_id=getattr(settings, "TELEGRAM_CHAT_ID", ""),
            telegram_message_ids=message_ids,
            payload_hash=_payload_hash(report.chunks),
            summary=report.summary,
        )
        self.stdout.write(self.style.SUCCESS(f"Fechamento diario enviado: {len(message_ids)} mensagem(ns)."))


def _parse_report_date(value):
    if not value:
        return timezone.localdate()
    try:
        return datetime.date.fromisoformat(value)
    except ValueError as exc:
        raise CommandError("Data invalida. Use YYYY-MM-DD.") from exc


def _payload_hash(chunks):
    return hashlib.sha256("\n\n".join(chunks).encode("utf-8")).hexdigest()
