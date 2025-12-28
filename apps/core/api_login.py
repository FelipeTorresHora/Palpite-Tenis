import json
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.contrib.auth import authenticate, login


@require_POST
def api_login(request):
    """
    API endpoint for AJAX login.
    Returns JSON response with success status.
    """
    try:
        data = json.loads(request.body)
        username = data.get('username', '')
        password = data.get('password', '')
    except json.JSONDecodeError:
        username = request.POST.get('username', '')
        password = request.POST.get('password', '')

    if not username or not password:
        return JsonResponse({
            'success': False,
            'error': 'Username e senha são obrigatórios.'
        }, status=400)

    user = authenticate(request, username=username, password=password)
    
    if user is not None:
        login(request, user)
        return JsonResponse({
            'success': True,
            'username': user.username
        })
    else:
        return JsonResponse({
            'success': False,
            'error': 'Usuário ou senha incorretos.'
        }, status=401)
