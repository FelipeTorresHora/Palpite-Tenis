from django.db import models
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
    
    # Status e datas
    status = models.CharField(
        max_length=3, choices=Status.choices, default=Status.SCHEDULED,
        verbose_name='Status'
    )
    scheduled_date = models.DateTimeField(verbose_name='Data Agendada')
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name='Finalizada em')
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        ordering = ['-scheduled_date']
        verbose_name = 'Partida'
        verbose_name_plural = 'Partidas'
    
    def __str__(self):
        return f"{self.player_1.name} vs {self.player_2.name} - {self.tournament_name}"
    
    def set_result(self, winner, score):
        """Define o resultado da partida."""
        from django.utils import timezone
        self.winner = winner
        self.score = score
        self.status = self.Status.COMPLETED
        self.completed_at = timezone.now()
        self.save()
        
        # Atualizar predições
        self._update_predictions()
    
    def _update_predictions(self):
        """Atualiza o campo is_correct das predições após resultado."""
        # Atualizar predições de usuários
        for prediction in self.user_predictions.all():
            prediction.is_correct = (prediction.predicted_winner == self.winner)
            prediction.save(update_fields=['is_correct'])
        
        # Atualizar predição ML
        if hasattr(self, 'ml_prediction'):
            self.ml_prediction.is_correct = (self.ml_prediction.predicted_winner == self.winner)
            self.ml_prediction.save(update_fields=['is_correct'])
