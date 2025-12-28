from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from django.utils import timezone
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.urls import reverse
from django.conf import settings
from django.middleware.csrf import get_token

from apps.matches.models import Match
from apps.predictions.models import UserPrediction, MLPrediction
from ml.predictor import get_predictor, make_prediction


@login_required
def match_prediction_view(request, match_id):
    """
    View para fazer palpite em uma partida.
    """
    match = get_object_or_404(Match, id=match_id)
    
    # Verificar se a partida ainda está aberta para palpites
    if match.status != Match.Status.SCHEDULED:
        messages.warning(request, 'Esta partida não está mais aberta para palpites.')
        return redirect('core:dashboard')
    
    # Verificar se já existe palpite do usuário
    existing_prediction = UserPrediction.objects.filter(
        user=request.user, match=match
    ).first()
    
    # Gerar predição ML se ainda não existir
    ml_prediction = getattr(match, 'ml_prediction', None)
    if not ml_prediction:
        try:
            ml_prediction = make_prediction(match)
        except Exception as e:
            messages.error(request, f'Erro ao gerar predição ML: {str(e)}')
            ml_prediction = None
    
    if request.method == 'POST':
        winner_id = request.POST.get('winner_id')
        confidence = float(request.POST.get('confidence', 0.5))
        
        # Validar jogador
        if winner_id not in [str(match.player_1.id), str(match.player_2.id)]:
            messages.error(request, 'Jogador inválido.')
            return redirect('predictions:match_prediction', match_id=match_id)
        
        # Criar ou atualizar palpite do usuário
        user_pred, created = UserPrediction.objects.update_or_create(
            user=request.user,
            match=match,
            defaults={
                'predicted_winner_id': winner_id,
                'confidence': min(max(confidence, 0.5), 1.0)  # Clamp entre 0.5 e 1.0
            }
        )
        
        action = 'registrado' if created else 'atualizado'
        messages.success(request, f'Palpite {action} com sucesso!')
        return redirect('predictions:match_prediction', match_id=match_id)
    
    # GET: renderizar formulário
    context = {
        'match': match,
        'existing_prediction': existing_prediction,
        'ml_prediction': ml_prediction
    }
    return render(request, 'predictions/match_prediction.html', context)


def dashboard_view(request):
    """
    Dashboard com gráfico comparativo Usuário vs ML.
    """
    import json
    
    user = request.user if request.user.is_authenticated else None
    
    # Dados para o gráfico
    chart_data = get_cumulative_performance_data(user)
    
    # Estatísticas gerais
    stats = get_overall_stats(user)
    stats_json = json.dumps(stats)
    
    # Partidas recentes
    recent_matches = Match.objects.filter(
        status=Match.Status.COMPLETED
    ).select_related('player_1', 'player_2', 'winner')[:10]
    
    # Próximas partidas (para palpitar)
    upcoming_matches = Match.objects.filter(
        status=Match.Status.SCHEDULED
    ).select_related('player_1', 'player_2').order_by('scheduled_date')[:5]
    
    context = {
        'chart_data': chart_data,
        'stats': stats,
        'stats_json': stats_json,
        'recent_matches': recent_matches,
        'upcoming_matches': upcoming_matches,
        "django_context": {
            "isAuthenticated": request.user.is_authenticated,
            "username": request.user.username if request.user.is_authenticated else "",
            "loginUrl": reverse("login"),
            "logoutUrl": reverse("logout"),
            "matchesUrl": reverse("predictions:matches_list"),
            "apiLoginUrl": reverse("core:api_login"),
            "registerUrl": reverse("core:register"),
            "csrfToken": get_token(request),
            "stats": stats, # Assuming frontend wants this object or json
            "chartData": chart_data,
        }
    }
    return render(request, 'predictions/dashboard.html', context)


def get_cumulative_performance_data(user=None):
    """
    Calcula dados de performance cumulativa para o gráfico.
    """
    import json
    
    # Performance ML
    ml_predictions = MLPrediction.objects.filter(
        is_correct__isnull=False
    ).annotate(
        date=TruncDate('created_at')
    ).values('date').annotate(
        correct=Count('id', filter=Q(is_correct=True)),
        total=Count('id')
    ).order_by('date')
    
    # Performance Usuário
    user_predictions = []
    if user and user.is_authenticated:
        user_predictions = UserPrediction.objects.filter(
            user=user, is_correct__isnull=False
        ).annotate(
            date=TruncDate('created_at')
        ).values('date').annotate(
            correct=Count('id', filter=Q(is_correct=True)),
            total=Count('id')
        ).order_by('date')
    
    # Processar dados cumulativos
    ml_cumulative = []
    user_cumulative = []
    ml_total_correct = 0
    ml_total = 0
    user_total_correct = 0
    user_total = 0
    
    for item in ml_predictions:
        ml_total_correct += item['correct']
        ml_total += item['total']
        accuracy = (ml_total_correct / ml_total * 100) if ml_total > 0 else 0
        ml_cumulative.append({
            'date': item['date'].isoformat(),
            'accuracy': round(accuracy, 2)
        })
    
    for item in user_predictions:
        user_total_correct += item['correct']
        user_total += item['total']
        accuracy = (user_total_correct / user_total * 100) if user_total > 0 else 0
        user_cumulative.append({
            'date': item['date'].isoformat(),
            'accuracy': round(accuracy, 2)
        })
    
    return json.dumps({
        'ml_performance': ml_cumulative,
        'user_performance': user_cumulative
    })


def get_overall_stats(user=None):
    """
    Calcula estatísticas gerais.
    """
    # Stats ML
    ml_total = MLPrediction.objects.filter(is_correct__isnull=False).count()
    ml_correct = MLPrediction.objects.filter(is_correct=True).count()
    ml_accuracy = (ml_correct / ml_total * 100) if ml_total > 0 else 0
    
    # Stats Usuário
    user_total = 0
    user_correct = 0
    user_accuracy = 0
    
    if user and user.is_authenticated:
        user_total = UserPrediction.objects.filter(user=user, is_correct__isnull=False).count()
        user_correct = UserPrediction.objects.filter(user=user, is_correct=True).count()
        user_accuracy = (user_correct / user_total * 100) if user_total > 0 else 0
    
    return {
        'ml_total': ml_total,
        'ml_correct': ml_correct,
        'ml_accuracy': round(ml_accuracy, 1),
        'user_total': user_total,
        'user_correct': user_correct,
        'user_accuracy': round(user_accuracy, 1),
    }


def matches_list_view(request):
    """
    Lista de partidas para fazer palpites com paginação.
    """
    import json
    from django.core.paginator import Paginator
    
    status_filter = request.GET.get('status', 'all')
    page_number = request.GET.get('page', 1)
    
    matches = Match.objects.select_related('player_1', 'player_2', 'winner')
    
    if status_filter == 'scheduled':
        matches = matches.filter(status=Match.Status.SCHEDULED)
    elif status_filter == 'completed':
        matches = matches.filter(status=Match.Status.COMPLETED)
    
    matches = matches.order_by('-scheduled_date')
    
    # Paginação: 12 partidas por página
    paginator = Paginator(matches, 12)
    page_obj = paginator.get_page(page_number)
    
    # Carregar palpites existentes do usuário
    user_predictions = {}
    if request.user.is_authenticated:
        match_ids = [m.id for m in page_obj]
        existing_predictions = UserPrediction.objects.filter(
            user=request.user,
            match_id__in=match_ids
        ).select_related('predicted_winner')
        user_predictions = {
            pred.match_id: pred.predicted_winner_id 
            for pred in existing_predictions
        }
    
    # Serialize matches to JSON for React frontend
    matches_data = [
        {
            'id': m.id,
            'player_1_id': m.player_1.id,
            'player_1_name': m.player_1.name,
            'player_2_id': m.player_2.id,
            'player_2_name': m.player_2.name,
            'tournament_name': m.tournament_name,
            'round_name': m.round_name or '',
            'surface': m.surface,
            'scheduled_date': m.scheduled_date.strftime('%d/%m/%Y %H:%M') if m.scheduled_date else '',
            'status': m.status,
            'score': m.score or '',
            'winner_id': m.winner.id if m.winner else None,
        }
        for m in page_obj
    ]
    
    matches_json = json.dumps(matches_data)
    
    # Informações de paginação
    pagination_info = {
        "currentPage": page_obj.number,
        "totalPages": paginator.num_pages,
        "hasNext": page_obj.has_next(),
        "hasPrevious": page_obj.has_previous(),
        "totalMatches": paginator.count,
    }
    
    context = {
        'matches': page_obj,
        'matches_json': matches_json,
        'status_filter': status_filter,
        "django_context": {
            "isAuthenticated": request.user.is_authenticated,
            "username": request.user.username if request.user.is_authenticated else "",
            "logoutUrl": reverse("logout"),
            "homeUrl": reverse("predictions:dashboard"),
            "matchesUrl": reverse("predictions:matches_list"),
            "apiPredictUrl": reverse("predictions:api_save_prediction"),
            "csrfToken": get_token(request),
            "statusFilter": status_filter,
            "matches": matches_data,
            "pagination": pagination_info,
            "userPredictions": user_predictions,
        }
    }

    return render(request, 'predictions/matches_list.html', context)


@login_required
def api_save_prediction(request):
    """
    API endpoint para salvar palpite do usuário via AJAX.
    """
    import json
    
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Método não permitido'}, status=405)
    
    try:
        data = json.loads(request.body)
        match_id = data.get('match_id')
        winner_id = data.get('winner_id')
        
        if not match_id or not winner_id:
            return JsonResponse({'success': False, 'error': 'Dados incompletos'}, status=400)
        
        # Buscar a partida
        match = get_object_or_404(Match, id=match_id)
        
        # Verificar se a partida ainda está aberta
        if match.status != Match.Status.SCHEDULED:
            return JsonResponse({'success': False, 'error': 'Partida não está mais aberta'}, status=400)
        
        # Validar jogador
        if winner_id not in [match.player_1_id, match.player_2_id]:
            return JsonResponse({'success': False, 'error': 'Jogador inválido'}, status=400)
        
        # Criar ou atualizar palpite
        prediction, created = UserPrediction.objects.update_or_create(
            user=request.user,
            match=match,
            defaults={
                'predicted_winner_id': winner_id,
                'confidence': 0.7  # Valor padrão
            }
        )
        
        return JsonResponse({
            'success': True,
            'created': created,
            'prediction_id': prediction.id,
            'winner_id': winner_id
        })
        
    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'error': 'JSON inválido'}, status=400)
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)}, status=500)

