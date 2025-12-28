from django.contrib import admin
from .models import Player


@admin.register(Player)
class PlayerAdmin(admin.ModelAdmin):
    list_display = ['name', 'current_atp_rank', 'current_elo', 'age', 'win_rate_last_10']
    list_filter = ['current_atp_rank']
    search_fields = ['name']
    ordering = ['current_atp_rank']
