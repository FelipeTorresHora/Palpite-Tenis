from django.contrib import admin
from .models import UserPrediction, MLPrediction


@admin.register(UserPrediction)
class UserPredictionAdmin(admin.ModelAdmin):
    list_display = ['user', 'match', 'predicted_winner', 'confidence', 'is_correct', 'created_at']
    list_filter = ['is_correct', 'created_at', 'user']
    search_fields = ['user__username', 'match__tournament_name', 'predicted_winner__name']
    ordering = ['-created_at']


@admin.register(MLPrediction)
class MLPredictionAdmin(admin.ModelAdmin):
    list_display = ['match', 'predicted_winner', 'confidence_percentage', 'is_correct', 'created_at']
    list_filter = ['is_correct', 'created_at']
    search_fields = ['match__tournament_name', 'predicted_winner__name']
    ordering = ['-created_at']
    
    def confidence_percentage(self, obj):
        return f"{obj.confidence_percentage:.1f}%"
    confidence_percentage.short_description = 'Confiança'
