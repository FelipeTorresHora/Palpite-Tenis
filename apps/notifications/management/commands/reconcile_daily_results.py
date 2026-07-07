import datetime

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.notifications.models import DailyReportDelivery
from apps.notifications.services import refresh_results_for_date


class Command(BaseCommand):
    help = "Reconcilia resultados tardios sem envio de Telegram."

    def add_arguments(self, parser):
        parser.add_argument("--date", type=str, help="Data local YYYY-MM-DD. Padrao: ontem.")

    def handle(self, *args, **options):
        report_date = _parse_report_date(options["date"])

        if DailyReportDelivery.objects.sent_exists(
            report_date, DailyReportDelivery.ReportType.RECONCILIATION
        ):
            self.stdout.write("Reconciliacao diaria ja registrada para esta data.")
            return

        imported, updated = refresh_results_for_date(report_date)
        DailyReportDelivery.objects.create(
            report_date=report_date,
            report_type=DailyReportDelivery.ReportType.RECONCILIATION,
            status=DailyReportDelivery.Status.SENT,
            summary={"imported": imported, "updated": updated},
        )
        self.stdout.write(
            self.style.SUCCESS(
                f"Reconciliacao registrada: importadas={imported}, atualizadas={updated}."
            )
        )


def _parse_report_date(value):
    if not value:
        return timezone.localdate() - datetime.timedelta(days=1)
    try:
        return datetime.date.fromisoformat(value)
    except ValueError as exc:
        raise CommandError("Data invalida. Use YYYY-MM-DD.") from exc
