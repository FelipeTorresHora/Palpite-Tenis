from django.urls import path
from . import views

app_name = 'predictions'

urlpatterns = [
    path('', views.dashboard_view, name='dashboard'),
    path('match/<int:match_id>/', views.match_prediction_view, name='match_prediction'),
    path('matches/', views.matches_list_view, name='matches_list'),
    
    path('tournaments/', views.tournaments_view, name='tournaments'),

    # API endpoints
    path('api/predict/', views.api_save_prediction, name='api_save_prediction'),
]

