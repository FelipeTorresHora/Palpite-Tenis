from django.core.management.base import BaseCommand
from django.utils import timezone
import datetime

from apps.matches.services import FlashscoreService


class Command(BaseCommand):
    help = 'Atualiza resultados das partidas (status, vencedor e placar)'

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
            datetime.datetime.strptime(date_str, '%Y-%m-%d')
        except ValueError:
            self.stdout.write(self.style.ERROR(f"Data inválida: {date_str}. Use o formato YYYY-MM-DD"))
            return

        self.stdout.write(f"Atualizando resultados para a data: {date_str}")

        service = FlashscoreService()
        try:
            count = service.update_results(date_str)
            self.stdout.write(self.style.SUCCESS(f"Sucesso! {count} partidas atualizadas."))
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Erro ao atualizar resultados: {str(e)}"))
