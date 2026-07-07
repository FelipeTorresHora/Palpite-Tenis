from django.core.management.base import BaseCommand
import datetime

from django.utils import timezone

from apps.matches.services import OddsAPIService


class Command(BaseCommand):
    help = (
        "Atualiza resultados das partidas via OddsAPI. "
        "Limitacao: no plano gratuito, datas historicas podem retornar apenas partidas finalizadas hoje."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--date',
            type=str,
            help='Data para atualizar resultados (formato YYYY-MM-DD). Padrão é hoje.',
        )

    def handle(self, *args, **options):
        date_str = options['date']
        if not date_str:
            date_str = timezone.now().strftime('%Y-%m-%d')

        try:
            report_date = datetime.date.fromisoformat(date_str)
        except ValueError:
            self.stdout.write(self.style.ERROR(f"Data inválida: {date_str}. Use o formato YYYY-MM-DD"))
            return

        self.stdout.write(f"Atualizando resultados via OddsAPI para a data: {report_date:%Y-%m-%d}")

        try:
            imported, updated = OddsAPIService().import_results_for_date(report_date)
            self.stdout.write(
                self.style.SUCCESS(
                    f"Sucesso! importadas={imported}, atualizadas={updated}."
                )
            )
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Erro ao atualizar resultados: {str(e)}"))
