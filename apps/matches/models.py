from django.db import models, transaction
from apps.players.models import Player


class Match(models.Model):
    """Representa uma partida entre dois jogadores."""
    
    class Surface(models.TextChoices):
        HARD = 'H', 'Hard'
        CLAY = 'C', 'Clay'
        GRASS = 'G', 'Grass'
    
    class Status(models.TextChoices):
        SCHEDULED = 'SCH', 'Agendada'
        IN_PROGRESS = 'INP', 'Em Andamento'
        COMPLETED = 'COM', 'Finalizada'
        CANCELLED = 'CAN', 'Cancelada'
    
    # Jogadores
    player_1 = models.ForeignKey(
        Player, on_delete=models.CASCADE, related_name='matches_as_player_1',
        verbose_name='Jogador 1'
    )
    player_2 = models.ForeignKey(
        Player, on_delete=models.CASCADE, related_name='matches_as_player_2',
        verbose_name='Jogador 2'
    )
    
    # Detalhes da partida
    tournament_name = models.CharField(max_length=200, verbose_name='Torneio')
    round_name = models.CharField(max_length=50, verbose_name='Rodada')
    surface = models.CharField(
        max_length=1, choices=Surface.choices, default=Surface.HARD,
        verbose_name='Superfície'
    )
    best_of = models.IntegerField(default=3, verbose_name='Melhor de')
    
    # Resultado
    winner = models.ForeignKey(
        Player, on_delete=models.SET_NULL, null=True, blank=True, 
        related_name='matches_won', verbose_name='Vencedor'
    )
    score = models.CharField(max_length=50, blank=True, verbose_name='Placar')
    
    # Odds — mercado Winner (marketId=121)
    odds_player_1 = models.FloatField(null=True, blank=True, verbose_name='Odds Winner P1')
    odds_player_2 = models.FloatField(null=True, blank=True, verbose_name='Odds Winner P2')

    # Odds — 1º Set Vencedor (marketId=123)
    odds_set1_p1 = models.FloatField(null=True, blank=True, verbose_name='Odds 1º Set P1')
    odds_set1_p2 = models.FloatField(null=True, blank=True, verbose_name='Odds 1º Set P2')

    # Odds — 2º Set Vencedor (marketId=125)
    odds_set2_p1 = models.FloatField(null=True, blank=True, verbose_name='Odds 2º Set P1')
    odds_set2_p2 = models.FloatField(null=True, blank=True, verbose_name='Odds 2º Set P2')

    # Odds — Total de Games O/U (marketId~1237, mainLine)
    odds_total_games_line  = models.FloatField(null=True, blank=True, verbose_name='Total Games Linha')
    odds_total_games_over  = models.FloatField(null=True, blank=True, verbose_name='Total Games Over')
    odds_total_games_under = models.FloatField(null=True, blank=True, verbose_name='Total Games Under')

    # Odds — Total de Games 1º Set O/U (marketId~12269, mainLine)
    odds_set1_games_line  = models.FloatField(null=True, blank=True, verbose_name='Set 1 Games Linha')
    odds_set1_games_over  = models.FloatField(null=True, blank=True, verbose_name='Set 1 Games Over')
    odds_set1_games_under = models.FloatField(null=True, blank=True, verbose_name='Set 1 Games Under')
    
    # Status e datas
    status = models.CharField(
        max_length=3, choices=Status.choices, default=Status.SCHEDULED,
        verbose_name='Status'
    )
    scheduled_date = models.DateTimeField(verbose_name='Data Agendada')
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name='Finalizada em')
    
    # Identificador externo (OddsAPI)
    fixture_id = models.CharField(max_length=120, null=True, blank=True, unique=True, verbose_name='Fixture ID (OddsAPI)')

    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-scheduled_date']
        verbose_name = 'Partida'
        verbose_name_plural = 'Partidas'
        indexes = [
            models.Index(fields=['status', 'scheduled_date']),
            models.Index(fields=['tournament_name']),
        ]
    
    def __str__(self):
        return f"{self.player_1.name} vs {self.player_2.name} - {self.tournament_name}"
    
    def set_result(self, winner, score):
        """Define o resultado da partida."""
        from django.utils import timezone
        with transaction.atomic():
            self.winner = winner
            self.score = score
            self.status = self.Status.COMPLETED
            self.completed_at = timezone.now()
            self.save()
            self._update_predictions()

    def _update_predictions(self):
        """Atualiza is_correct de todas as predições após resultado."""
        from apps.predictions.models import UserPrediction

        preds = list(self.user_predictions.all())
        for p in preds:
            p.is_correct = (p.predicted_winner == self.winner)
        if preds:
            UserPrediction.objects.bulk_update(preds, ['is_correct'])

        if hasattr(self, 'ml_prediction'):
            self.ml_prediction.is_correct = (self.ml_prediction.predicted_winner == self.winner)
            self.ml_prediction.save(update_fields=['is_correct'])
