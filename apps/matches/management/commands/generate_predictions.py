from django.core.management.base import BaseCommand
from django.utils import timezone
import datetime

from apps.matches.models import Match
from ml.predictor import make_prediction, XGB_AVAILABLE


class Command(BaseCommand):
    help = 'Gera predições ML em lote para partidas agendadas'

    def add_arguments(self, parser):
        parser.add_argument(
            '--date',
            type=str,
            help='Data para gerar predições (formato YYYY-MM-DD). Padrão é hoje.',
        )

    def handle(self, *args, **options):
        if not XGB_AVAILABLE:
            self.stdout.write(self.style.ERROR("XGBoost não instalado. Execute: pip install xgboost"))
            return

        date_str = options['date']
        if not date_str:
            date_str = timezone.now().strftime('%Y-%m-%d')

        try:
            datetime.datetime.strptime(date_str, '%Y-%m-%d')
        except ValueError:
            self.stdout.write(self.style.ERROR(f"Data inválida: {date_str}. Use o formato YYYY-MM-DD"))
            return

        matches = Match.objects.filter(
            scheduled_date__date=date_str,
            status=Match.Status.SCHEDULED,
        ).select_related('player_1', 'player_2')

        if not matches:
            self.stdout.write("Nenhuma partida agendada para gerar predição.")
            return

        pred_count = 0
        for match in matches:
            self._ensure_player_defaults(match.player_1)
            self._ensure_player_defaults(match.player_2)
            try:
                make_prediction(match)
                pred_count += 1
            except Exception as e:
                self.stdout.write(self.style.WARNING(f"Erro na predição da partida {match}: {e}"))

        self.stdout.write(self.style.SUCCESS(f"Predições geradas: {pred_count}"))

    def _ensure_player_defaults(self, player):
        updated = False

        if player.age is None:
            player.age = 25
            updated = True
        if player.height_cm is None:
            player.height_cm = 180
            updated = True
        if player.current_atp_rank is None:
            player.current_atp_rank = 100
            updated = True
        if player.current_elo is None:
            player.current_elo = 1500
            updated = True

        if updated:
            player.save(update_fields=['age', 'height_cm', 'current_atp_rank', 'current_elo'])
