from django.db import models


class Player(models.Model):
    """Representa um jogador de tênis."""
    
    name = models.CharField(max_length=200, unique=True)
    
    # Atributos para features do modelo ML
    current_atp_rank = models.IntegerField(null=True, blank=True)
    current_elo = models.FloatField(null=True, blank=True, default=1500.0)
    age = models.IntegerField(null=True, blank=True)
    height_cm = models.IntegerField(null=True, blank=True)
    
    # Estatísticas recentes (últimas 10 partidas)
    win_rate_last_10 = models.FloatField(default=0.5)
    avg_aces_last_10 = models.FloatField(default=0.0)
    avg_first_serve_pct = models.FloatField(default=0.6)
    avg_break_points_saved = models.FloatField(default=0.5)
    
    # Metadata
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        ordering = ['current_atp_rank']
        verbose_name = 'Jogador'
        verbose_name_plural = 'Jogadores'
    
    def __str__(self):
        rank = f"#{self.current_atp_rank}" if self.current_atp_rank else "N/R"
        return f"{self.name} ({rank})"
