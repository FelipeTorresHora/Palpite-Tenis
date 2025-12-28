from django.shortcuts import render, redirect
from django.contrib.auth.models import User
from django.contrib.auth import login, authenticate
from django.contrib import messages
from django.urls import reverse
from django.conf import settings
from django.middleware.csrf import get_token
from .models import UserProfile
from apps.predictions.views import get_cumulative_performance_data, get_overall_stats

def landing_view(request):
    if request.user.is_authenticated:
        return redirect(settings.LOGIN_REDIRECT_URL)
        
    context = {
        "django_context": {
            "isAuthenticated": request.user.is_authenticated,
            "username": request.user.username if request.user.is_authenticated else "",
            "loginUrl": reverse("login"),
            "logoutUrl": reverse("logout"),
            "matchesUrl": reverse("predictions:matches_list"),
            "apiLoginUrl": reverse("core:api_login"),
            "registerUrl": reverse("core:register"),
            "csrfToken": get_token(request),
        }
    }
    return render(request, "predictions/landing.html", context) 

def register_view(request):
    if request.method == "POST":
        name = request.POST.get("name")
        email = request.POST.get("email")
        phone = request.POST.get("phone")
        password = request.POST.get("password")
        
        if User.objects.filter(email=email).exists():
            messages.error(request, "Email já cadastrado.")
            return redirect("core:landing") # Or handled via AJAX if we were doing that, but form submit is simpler
            
        try:
            # Create User
            user = User.objects.create_user(username=email, email=email, password=password)
            user.first_name = name
            user.save()
            
            # Update Profile
            # Profile created by signal, just update it
            if phone:
                user.profile.phone = phone
                user.profile.save()
            
            # Login
            login(request, user, backend='apps.core.backends.EmailBackend')
            
            return redirect(settings.LOGIN_REDIRECT_URL)
            
        except Exception as e:
            messages.error(request, f"Erro ao criar conta: {str(e)}")
            return redirect("core:landing")

    return redirect("core:landing")

def dashboard_view(request):
    # Just a placeholder if predictions app handles the real dashboard
    # based on urls.py inspection, core/urls might not need this if it points to predictions
    return redirect("predictions:dashboard") 
