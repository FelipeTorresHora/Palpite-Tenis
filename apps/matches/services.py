import requests
import datetime
from django.utils import timezone
from django.conf import settings
from .models import Match
from apps.players.models import Player

class FlashscoreService:
    BASE_URL = "https://flashscore4.p.rapidapi.com/api/flashscore/v1/match/list/2"
    
    # Header configurado conforme solicitado
    HEADERS = {
        "x-rapidapi-key": settings.RAPIDAPI_KEY,
        "x-rapidapi-host": "flashscore4.p.rapidapi.com"
    }

    def get_matches(self, date_str):
        """
        Busca partidas para uma data específica (YYYY-MM-DD).
        """
        if not settings.RAPIDAPI_KEY:
            raise ValueError("RAPIDAPI_KEY não configurada. Defina no .env.")
        url = f"{self.BASE_URL}/{date_str}"
        response = requests.get(url, headers=self.HEADERS)
        response.raise_for_status()
        return response.json()

    def import_matches(self, date_str):
        """
        Importa partidas da API e salva no banco de dados.
        """
        data = self.get_matches(date_str)
        imported_count = 0
        
        # A resposta é uma lista de torneios
        for tournament_data in data:
            tournament_name = tournament_data.get('name')
            matches = tournament_data.get('matches', [])
            
            # Pular se não for uma lista (segurança)
            if not isinstance(matches, list):
                continue

            for match_data in matches:
                self._process_single_match(match_data, tournament_name)
                imported_count += 1
                
        return imported_count

    def _process_single_match(self, match_data, tournament_name):
        """
        Processa uma única partida e cria/atualiza os objetos no banco.
        """
        # Extrair dados básicos
        timestamp = match_data.get('timestamp')
        if timestamp:
            scheduled_date = datetime.datetime.fromtimestamp(timestamp, tz=datetime.timezone.utc)
        else:
            scheduled_date = timezone.now() # Fallback

        # Processar times/jogadores
        home_team_data = match_data.get('home_team', {})
        away_team_data = match_data.get('away_team', {})
        
        player1 = self._get_or_create_player(home_team_data)
        player2 = self._get_or_create_player(away_team_data)
        
        if not player1 or not player2:
            print(f"Skipping match in {tournament_name}: Missing players")
            return

        # Verificar se partida já existe (evitar duplicatas)
        # Critério: Mesmos jogadores e data próxima (mesmo dia)
        match_qs = Match.objects.filter(
            player_1=player1,
            player_2=player2,
            scheduled_date__date=scheduled_date.date()
        )
        
        if match_qs.exists():
            match = match_qs.first()
            # Poderíamos atualizar status aqui se necessário
        else:
            match = Match(
                player_1=player1,
                player_2=player2,
                scheduled_date=scheduled_date
            )

        # Atualizar campos
        match.tournament_name = tournament_name or "Unknown Tournament"
        match.round_name = match_data.get('stage') or "Group/Round"
        
        # Tentar inferir superfície do nome do torneio se possível, senão usar default
        # O exemplo mostra: "ITF MEN - SINGLES: M15 Monastir 47 (Tunisia), hard"
        surface_lower = str(tournament_name).lower()
        if 'clay' in surface_lower:
            match.surface = Match.Surface.CLAY
        elif 'grass' in surface_lower:
            match.surface = Match.Surface.GRASS
        else:
            match.surface = Match.Surface.HARD
            
        # Status da partida (simplificado por enquanto, sempre agendada se futuro, ou finalizada se passado com score)
        # O exemplo do usuário tem fields 'score': null. 
        # Se tiver score, poderíamos marcar como completada.
        if home_team_data.get('score') is not None and away_team_data.get('score') is not None:
             # Aqui precisaríamos de mais lógica para montar o "6-4 6-3" se vier separado
             pass

        match.save()

    def _get_or_create_player(self, team_data):
        """
        Cria ou recupera jogador baseado no nome.
        """
        name = team_data.get('name')
        if not name:
            return None
            
        # Tenta pegar pelo nome exato
        player, created = Player.objects.get_or_create(
            name=name,
            defaults={
                'current_atp_rank': None # A API não parece mandar rank nesse endpoint simples
            }
        )
        return player

    def update_results(self, date_str):
        """
        Atualiza resultados de partidas para uma data específica.
        """
        data = self.get_matches(date_str)
        updated_count = 0

        for tournament_data in data:
            tournament_name = tournament_data.get('name')
            matches = tournament_data.get('matches', [])
            if not isinstance(matches, list):
                continue

            for match_data in matches:
                updated = self._update_single_result(match_data, tournament_name)
                if updated:
                    updated_count += 1

        return updated_count

    def _update_single_result(self, match_data, tournament_name):
        """
        Atualiza resultado de uma única partida já existente.
        """
        timestamp = match_data.get('timestamp')
        if timestamp:
            scheduled_date = datetime.datetime.fromtimestamp(timestamp, tz=datetime.timezone.utc)
        else:
            return False

        home_team_data = match_data.get('home_team', {})
        away_team_data = match_data.get('away_team', {})

        player1 = self._get_or_create_player(home_team_data)
        player2 = self._get_or_create_player(away_team_data)

        if not player1 or not player2:
            return False

        match = Match.objects.filter(
            player_1=player1,
            player_2=player2,
            scheduled_date__date=scheduled_date.date()
        ).first()

        if not match or match.status == Match.Status.COMPLETED:
            return False

        home_score = home_team_data.get('score')
        away_score = away_team_data.get('score')

        if home_score is None or away_score is None:
            return False

        try:
            home_score_int = int(home_score)
            away_score_int = int(away_score)
        except (TypeError, ValueError):
            return False

        winner = player1 if home_score_int > away_score_int else player2
        score_str = f"{home_score_int}-{away_score_int}"

        match.set_result(winner, score_str)
        return True
