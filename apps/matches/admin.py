from django.contrib import admin
from .models import Match


@admin.register(Match)
class MatchAdmin(admin.ModelAdmin):
    list_display = ['__str__', 'tournament_name', 'round_name', 'surface', 'status', 'scheduled_date', 'winner']
    list_filter = ['status', 'surface', 'tournament_name']
    search_fields = ['player_1__name', 'player_2__name', 'tournament_name']
    ordering = ['-scheduled_date']
    date_hierarchy = 'scheduled_date'
    
    fieldsets = (
        ('Jogadores', {
            'fields': ('player_1', 'player_2')
        }),
        ('Detalhes do Torneio', {
            'fields': ('tournament_name', 'round_name', 'surface', 'best_of', 'scheduled_date')
        }),
        ('Resultado', {
            'fields': ('status', 'winner', 'score', 'completed_at'),
            'classes': ('collapse',)
        }),
    )
