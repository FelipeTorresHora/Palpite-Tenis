import datetime
import hashlib

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.matches.services import OddsAPIService
from apps.notifications.models import DailyReportDelivery
from apps.notifications.reports import build_preview_report
from apps.notifications.services import ensure_predictions_for_date
from apps.notifications.telegram import (
    TelegramClient,
    TelegramConfigurationError,
    TelegramDeliveryError,
)


class Command(BaseCommand):
    help = "Envia a previa diaria de partidas ATP para o Telegram."

    def add_arguments(self, parser):
        parser.add_argument("--date", type=str, help="Data local YYYY-MM-DD. Padrao: hoje.")
        parser.add_argument("--attempt", type=int, default=1)
        parser.add_argument("--final-attempt", action="store_true")
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        report_date = _parse_report_date(options["date"])
        attempt = options["attempt"]
        final_attempt = options["final_attempt"]

        if DailyReportDelivery.objects.sent_exists(report_date, DailyReportDelivery.ReportType.PREVIEW):
            self.stdout.write("Previa diaria ja enviada para esta data.")
            return

        if report_date == timezone.localdate():
            OddsAPIService().import_today_matches()

        ensure_predictions_for_date(report_date)
        report = build_preview_report(report_date)

        if report.summary["predicted_matches"] == 0 and not final_attempt:
            if options["dry_run"]:
                self.stdout.write("Dry run: previa sem jogos com previsao; tentativa seria ignorada.")
                return
            DailyReportDelivery.objects.create(
                report_date=report_date,
                report_type=DailyReportDelivery.ReportType.PREVIEW,
                status=DailyReportDelivery.Status.SKIPPED,
                attempt=attempt,
                final_attempt=False,
                summary={"reason": "no_predicted_matches", **report.summary},
            )
            self.stdout.write("Previa diaria sem jogos com previsao; tentativa ignorada.")
            return

        chunks = report.chunks
        summary = dict(report.summary)
        if report.summary["predicted_matches"] == 0:
            chunks = [_no_data_preview_message(report_date)]
            summary["reason"] = "final_no_predicted_matches"

        if options["dry_run"]:
            self.stdout.write("\n\n".join(chunks))
            return

        message_ids = []
        try:
            client = TelegramClient()
            for chunk in chunks:
                message_ids.append(client.send_message(chunk))
        except (TelegramConfigurationError, TelegramDeliveryError) as exc:
            DailyReportDelivery.objects.create(
                report_date=report_date,
                report_type=DailyReportDelivery.ReportType.PREVIEW,
                status=DailyReportDelivery.Status.FAILED,
                attempt=attempt,
                final_attempt=final_attempt,
                payload_hash=_payload_hash(chunks),
                summary=summary,
                error_message=str(exc),
            )
            raise CommandError(str(exc)) from exc

        DailyReportDelivery.objects.create(
            report_date=report_date,
            report_type=DailyReportDelivery.ReportType.PREVIEW,
            status=DailyReportDelivery.Status.SENT,
            attempt=attempt,
            final_attempt=final_attempt,
            sent_at=timezone.now(),
            telegram_chat_id=getattr(settings, "TELEGRAM_CHAT_ID", ""),
            telegram_message_ids=message_ids,
            payload_hash=_payload_hash(chunks),
            summary=summary,
        )
        self.stdout.write(self.style.SUCCESS(f"Previa diaria enviada: {len(message_ids)} mensagem(ns)."))


def _parse_report_date(value):
    if not value:
        return timezone.localdate()
    try:
        return datetime.date.fromisoformat(value)
    except ValueError as exc:
        raise CommandError("Data invalida. Use YYYY-MM-DD.") from exc


def _payload_hash(chunks):
    return hashlib.sha256("\n\n".join(chunks).encode("utf-8")).hexdigest()


def _no_data_preview_message(report_date):
    return (
        f"Falha operacional - previa diaria - {report_date:%d/%m/%Y}\n"
        "Nenhum jogo ATP com previsao foi encontrado na tentativa final."
    )
