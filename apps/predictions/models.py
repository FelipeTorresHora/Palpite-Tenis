from django.db import models
from django.contrib.auth.models import User
from apps.matches.models import Match
from apps.players.models import Player


class UserPrediction(models.Model):
    """Palpite do usuário para uma partida."""
    
    user = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='predictions',
        verbose_name='Usuário'
    )
    match = models.ForeignKey(
        Match, on_delete=models.CASCADE, related_name='user_predictions',
        verbose_name='Partida'
    )
    predicted_winner = models.ForeignKey(
        Player, on_delete=models.CASCADE, verbose_name='Vencedor Previsto'
    )
    confidence = models.FloatField(default=0.5, verbose_name='Confiança')
    
    # Resultado
    is_correct = models.BooleanField(null=True, blank=True, verbose_name='Acertou?')
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        unique_together = ['user', 'match']
        ordering = ['-created_at']
        verbose_name = 'Palpite do Usuário'
        verbose_name_plural = 'Palpites dos Usuários'
    
    def __str__(self):
        status = '✓' if self.is_correct else ('✗' if self.is_correct is False else '?')
        return f"{self.user.username} → {self.predicted_winner.name} [{status}]"


class MLPrediction(models.Model):
    """Predição do modelo de Machine Learning para uma partida."""
    
    match = models.OneToOneField(
        Match, on_delete=models.CASCADE, related_name='ml_prediction',
        verbose_name='Partida'
    )
    predicted_winner = models.ForeignKey(
        Player, on_delete=models.CASCADE, verbose_name='Vencedor Previsto'
    )
    
    # Probabilidades
    probability_player_1 = models.FloatField(verbose_name='Prob. Jogador 1')
    probability_player_2 = models.FloatField(verbose_name='Prob. Jogador 2')
    
    # Features usadas (armazenadas para auditoria)
    features_snapshot = models.JSONField(default=dict, verbose_name='Features Usadas')
    
    # Resultado
    is_correct = models.BooleanField(null=True, blank=True, verbose_name='Acertou?')
    
    # Timestamps
    created_at = models.DateTimeField(auto_now_add=True)
    
    class Meta:
        verbose_name = 'Predição ML'
        verbose_name_plural = 'Predições ML'
    
    def __str__(self):
        confidence = max(self.probability_player_1, self.probability_player_2) * 100
        status = '✓' if self.is_correct else ('✗' if self.is_correct is False else '?')
        return f"ML → {self.predicted_winner.name} ({confidence:.1f}%) [{status}]"
    
    @property
    def confidence_percentage(self):
        """Retorna a confiança do modelo em porcentagem."""
        return max(self.probability_player_1, self.probability_player_2) * 100
