from django.urls import path
from . import views
from .api_login import api_login

app_name = 'core'

urlpatterns = [
    path('', views.landing_view, name='landing'),
    path('register/', views.register_view, name='register'),
    path('api/login/', api_login, name='api_login'),
]
