from django.core.management.base import BaseCommand
from django.utils import timezone
from apps.matches.services import FlashscoreService
import datetime

class Command(BaseCommand):
    help = 'Importa partidas da API Flashscore'

    def add_arguments(self, parser):
        parser.add_argument(
            '--date',
            type=str,
            help='Data para importar partidas (formato YYYY-MM-DD). Padrão é hoje.',
        )

    def handle(self, *args, **options):
        date_str = options['date']
        
        if not date_str:
            date_str = timezone.now().strftime('%Y-%m-%d')
        
        try:
            # Validar formato da data
            datetime.datetime.strptime(date_str, '%Y-%m-%d')
        except ValueError:
            self.stdout.write(self.style.ERROR(f"Data inválida: {date_str}. Use o formato YYYY-MM-DD"))
            return

        self.stdout.write(f"Iniciando importação para a data: {date_str}")
        
        service = FlashscoreService()
        try:
            count = service.import_matches(date_str)
            self.stdout.write(self.style.SUCCESS(f"Sucesso! {count} partidas processadas."))
            
            # --- Pipeline ML ---
            self.stdout.write("Iniciando pipeline de predição...")
            from apps.matches.models import Match
            from ml.predictor import make_prediction, XGB_AVAILABLE
            
            if not XGB_AVAILABLE:
                self.stdout.write(self.style.WARNING("XGBoost não instalado. Pulando predições."))
                return

            # Buscar partidas do dia para prever
            matches = Match.objects.filter(scheduled_date__date=date_str)
            pred_count = 0
            
            for match in matches:
                try:
                    make_prediction(match)
                    pred_count += 1
                except Exception as e:
                    self.stdout.write(self.style.WARNING(f"Erro na predição da partida {match}: {e}"))
            
            self.stdout.write(self.style.SUCCESS(f"Pipeline ML concluído! {pred_count} predições geradas."))

        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Erro ao importar partidas: {str(e)}"))
