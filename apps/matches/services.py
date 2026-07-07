import logging
import requests
import datetime
from django.utils import timezone
from django.conf import settings
from .models import Match
from apps.players.models import Player

logger = logging.getLogger(__name__)

_CLAY_KEYWORDS = frozenset([
    "roland garros", "monte-carlo", "monte carlo", "madrid",
    "barcelona", "rome", "hamburg", "geneva", "lyon", "bucharest",
    "estoril", "marrakech", "munich", "houston", "belgrade",
    "istanbul", "santiago", "buenos aires", "rio de janeiro",
    "acapulco", "casablanca",
])
_GRASS_KEYWORDS = frozenset([
    "wimbledon", "queen's club", "queens club", "halle",
    "eastbourne", "nottingham", "s-hertogenbosch", "mallorca",
    "newport",
])


class OddsAPIService:
    BASE_URL = "https://odds-api1.p.rapidapi.com"
    SPORT_ID = 12  # Tennis
    BOOKMAKER = "stake"
    REQUEST_TIMEOUT = 15

    # statusId mapping from OddsAPI
    STATUS_PRE_GAME = 0
    STATUS_IN_PROGRESS = 1
    STATUS_FINISHED = 2

    # mercado Winner (resultado final)
    WINNER_MARKET_ID = 121
    OUTCOME_P1_ID = 121   # participant1 no mercado Winner
    OUTCOME_P2_ID = 122   # participant2 no mercado Winner

    # mercado 1º Set Vencedor
    SET1_MARKET_ID = 123
    OUTCOME_SET1_P1 = 123
    OUTCOME_SET1_P2 = 124

    # mercado 2º Set Vencedor
    SET2_MARKET_ID = 125
    OUTCOME_SET2_P1 = 125
    OUTCOME_SET2_P2 = 126

    # mercado Total Games O/U — outcomes para identificação do tipo
    TOTAL_GAMES_MARKET_TYPE = "totals-games"
    TOTAL_GAMES_PERIOD = "result"

    # mercado Total Games 1º Set O/U
    SET1_GAMES_PERIOD = "p1"

    def __init__(self):
        self._market_cache: dict = {}
        self.headers = {
            "x-rapidapi-key": settings.ODDSAPI_KEY,
            "x-rapidapi-host": "odds-api1.p.rapidapi.com",
        }

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def import_today_matches(self):
        """
        Importa as partidas ATP de tênis do dia via OddsAPI.

        Fluxo:
        1. GET /fixtures/today?sportId=12  → filtra ATP
        2. GET /fixtures/odds/main para os fixtureIds em lote (bookmaker=stake)
        3. Cria/atualiza Match + Player para cada fixture
        4. Para partidas finalizadas: chama set_result() atualizando is_correct
        5. Para partidas novas e agendadas: gera MLPrediction

        Retorna: (imported_count, updated_count)
        """
        if not settings.ODDSAPI_KEY:
            raise ValueError("ODDSAPI_KEY não configurada. Defina no .env.")

        fixtures = self._get_today_fixtures()
        atp_fixtures = [f for f in fixtures if self._is_atp(f)]

        if not atp_fixtures:
            return 0, 0

        fixture_ids = [f["fixtureId"] for f in atp_fixtures]
        odds_map = self._get_odds_batch(fixture_ids)

        # Resolver handicaps dos mercados de totais encontrados
        self._resolve_market_handicaps(odds_map)

        imported_count = 0
        updated_count = 0

        for fixture in atp_fixtures:
            fid = fixture["fixtureId"]
            status_id = fixture.get("status", {}).get("statusId", -1)
            odds = odds_map.get(fid, {})

            match, is_new = self._process_fixture(fixture, odds)
            if match is None:
                continue

            if status_id == self.STATUS_FINISHED:
                updated = self._update_result_from_fixture(match, fixture)
                if updated:
                    updated_count += 1
            elif is_new and status_id == self.STATUS_PRE_GAME:
                self._try_make_prediction(match)
                imported_count += 1

        return imported_count, updated_count

    def import_historical_matches(self, start_ts: int, end_ts: int):
        """
        Importa partidas ATP finalizadas em um intervalo de tempo (epoch seconds).

        Usa GET /fixtures com statusId=2 e salva resultados reais.
        Retorna (imported, updated).
        """
        if not settings.ODDSAPI_KEY:
            raise ValueError("ODDSAPI_KEY não configurada.")

        fixtures = self._get(
            "/fixtures",
            {
                "sportId": self.SPORT_ID,
                "statusId": self.STATUS_FINISHED,
                "from": start_ts,
                "to": end_ts,
            },
        )
        atp_fixtures = [f for f in fixtures if self._is_atp(f)]
        logger.info("Fixtures ATP finalizados encontrados: %d", len(atp_fixtures))

        if not atp_fixtures:
            return 0, 0

        fixture_ids = [f["fixtureId"] for f in atp_fixtures]
        odds_map = self._get_odds_batch(fixture_ids)
        self._resolve_market_handicaps(odds_map)

        imported_count = 0
        updated_count = 0

        for fixture in atp_fixtures:
            fid = fixture["fixtureId"]
            odds = odds_map.get(fid, {})

            match, is_new = self._process_fixture(fixture, odds)
            if match is None:
                continue

            if is_new:
                imported_count += 1
                self._try_make_prediction(match)

            updated = self._update_result_from_fixture(match, fixture)
            if updated:
                updated_count += 1

        return imported_count, updated_count

    def import_results_for_date(self, report_date):
        """
        Atualiza resultados ATP para uma data local usando OddsAPI.

        Para hoje, usa /fixtures/today porque o plano gratuito retorna apenas
        finalizadas recentes no endpoint historico.
        """
        if report_date == timezone.localdate():
            return self.import_today_matches()

        current_timezone = timezone.get_current_timezone()
        start = timezone.make_aware(
            datetime.datetime.combine(report_date, datetime.time.min),
            current_timezone,
        )
        end = start + datetime.timedelta(days=1)
        return self.import_historical_matches(int(start.timestamp()), int(end.timestamp()))

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _get(self, path, params=None, raw=False):
        url = f"{self.BASE_URL}{path}"
        response = requests.get(url, headers=self.headers, params=params or {}, timeout=self.REQUEST_TIMEOUT)
        response.raise_for_status()
        return response.json()

    def _get_today_fixtures(self):
        return self._get("/fixtures/today", {"sportId": self.SPORT_ID})

    def _is_atp(self, fixture):
        category = (fixture.get("tournament") or {}).get("categoryName", "")
        return category.upper() == "ATP"

    def _get_odds_batch(self, fixture_ids):
        """
        Busca odds do bookmaker Stake para uma lista de fixtureIds.
        Retorna: {fixtureId: raw_fixture_data}
        """
        if not fixture_ids:
            return {}

        result = {}
        chunk_size = 50
        for i in range(0, len(fixture_ids), chunk_size):
            chunk = fixture_ids[i: i + chunk_size]
            try:
                data = self._get(
                    "/fixtures/odds/main",
                    {"fixtureIds": ",".join(chunk), "bookmakers": self.BOOKMAKER},
                )
                for fixture_data in data:
                    fid = fixture_data.get("fixtureId")
                    if fid:
                        result[fid] = fixture_data
            except Exception as e:
                logger.warning("Falha ao buscar odds para chunk offset=%d: %s", i, e)
        return result

    def _resolve_market_handicaps(self, odds_map):
        """
        Coleta todos os marketIds únicos dos mercados de totais encontrados
        e busca seus handicaps via GET /markets, cacheando o resultado.
        """
        unknown_ids = set()
        for fixture_data in odds_map.values():
            stake_odds = ((fixture_data.get("odds") or {}).get(self.BOOKMAKER)) or {}
            for entry in stake_odds.values():
                mid = entry.get("marketId")
                if mid and mid not in self._market_cache:
                    unknown_ids.add(mid)

        if not unknown_ids:
            return

        try:
            markets = self._get(
                "/markets",
                {"marketIds": ",".join(str(m) for m in unknown_ids)},
            )
            for m in markets:
                self._market_cache[m["marketId"]] = {
                    "handicap": m.get("handicap"),
                    "period": m.get("period"),
                    "marketType": m.get("marketType"),
                }
        except Exception as e:
            logger.warning("Falha ao buscar market definitions: %s", e)

    def _parse_stake_odds(self, fixture_data):
        """
        Extrai odds de todos os 5 mercados do bookmaker Stake.

        Estrutura da resposta:
          odds[bookmaker][oddsKey] = {outcomeId, marketId, price, active, ...}

        Mercados mapeados:
          121 → Winner (P1=121, P2=122)
          123 → 1º Set Vencedor (P1=123, P2=124)
          125 → 2º Set Vencedor (P1=125, P2=126)
          totals-games/result → Total Games O/U
          totals-games/p1    → Total Games 1º Set O/U
        """
        odds_by_bookmaker = fixture_data.get("odds") or {}
        stake_odds = odds_by_bookmaker.get(self.BOOKMAKER) or {}

        result = {
            "p1_odds": None,
            "p2_odds": None,
            "set1_p1": None,
            "set1_p2": None,
            "set2_p1": None,
            "set2_p2": None,
            "total_games_line": None,
            "total_games_over": None,
            "total_games_under": None,
            "set1_games_line": None,
            "set1_games_over": None,
            "set1_games_under": None,
        }

        if not stake_odds:
            return result

        for entry in stake_odds.values():
            if not entry.get("active", True):
                continue

            mid = entry.get("marketId")
            oid = entry.get("outcomeId")
            price = self._to_float(entry.get("price"))

            if mid == self.WINNER_MARKET_ID:
                if oid == self.OUTCOME_P1_ID:
                    result["p1_odds"] = price
                elif oid == self.OUTCOME_P2_ID:
                    result["p2_odds"] = price

            elif mid == self.SET1_MARKET_ID:
                if oid == self.OUTCOME_SET1_P1:
                    result["set1_p1"] = price
                elif oid == self.OUTCOME_SET1_P2:
                    result["set1_p2"] = price

            elif mid == self.SET2_MARKET_ID:
                if oid == self.OUTCOME_SET2_P1:
                    result["set2_p1"] = price
                elif oid == self.OUTCOME_SET2_P2:
                    result["set2_p2"] = price

            else:
                # Mercados de totais — identifica pelo tipo e período via cache
                market_def = self._market_cache.get(mid, {})
                mtype = market_def.get("marketType", "")
                period = market_def.get("period", "")
                handicap = market_def.get("handicap")

                if mtype == self.TOTAL_GAMES_MARKET_TYPE:
                    if period == self.TOTAL_GAMES_PERIOD:
                        # Total Games resultado final
                        # outcomeId par → Over, ímpar → Under (convenção OddsAPI)
                        # Usa: menor outcomeId do market = Over, maior = Under
                        if result["total_games_line"] is None and handicap is not None:
                            result["total_games_line"] = handicap
                        # Identifica Over/Under pela posição dentro do mercado
                        # outcomeId == marketId → Over, outcomeId == marketId+1 → Under
                        if oid == mid:
                            result["total_games_over"] = price
                        elif oid == mid + 1:
                            result["total_games_under"] = price

                    elif period == self.SET1_GAMES_PERIOD:
                        # Total Games 1º Set
                        if result["set1_games_line"] is None and handicap is not None:
                            result["set1_games_line"] = handicap
                        if oid == mid:
                            result["set1_games_over"] = price
                        elif oid == mid + 1:
                            result["set1_games_under"] = price

        return result

    @staticmethod
    def _to_float(value):
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    def _process_fixture(self, fixture, fixture_odds_data):
        """
        Cria ou atualiza um Match a partir de um fixture do OddsAPI.
        Retorna: (match, is_new) ou (None, False) se dados incompletos.
        """
        fid = fixture.get("fixtureId")
        participants = fixture.get("participants") or {}
        tournament = fixture.get("tournament") or {}

        p1_name = participants.get("participant1Name")
        p2_name = participants.get("participant2Name")

        if not p1_name or not p2_name or not fid:
            return None, False

        player1 = self._get_or_create_player(p1_name)
        player2 = self._get_or_create_player(p2_name)

        start_time = fixture.get("startTime")
        if start_time:
            scheduled_date = datetime.datetime.fromtimestamp(
                start_time, tz=datetime.timezone.utc
            )
        else:
            scheduled_date = timezone.now()

        tournament_name = tournament.get("tournamentName") or "Unknown Tournament"
        round_name = fixture.get("roundName") or "Round"
        surface = self._infer_surface(tournament_name)

        match_defaults = {
            "player_1": player1,
            "player_2": player2,
            "tournament_name": tournament_name,
            "round_name": round_name,
            "surface": surface,
            "scheduled_date": scheduled_date,
        }

        match, is_new = Match.objects.get_or_create(
            fixture_id=fid,
            defaults=match_defaults,
        )

        # Parsear odds de todos os mercados
        odds = self._parse_stake_odds(fixture_odds_data) if fixture_odds_data else {}

        # Atualizar odds (podem ter mudado desde o último import)
        update_fields = []
        odds_field_map = {
            "p1_odds":           "odds_player_1",
            "p2_odds":           "odds_player_2",
            "set1_p1":           "odds_set1_p1",
            "set1_p2":           "odds_set1_p2",
            "set2_p1":           "odds_set2_p1",
            "set2_p2":           "odds_set2_p2",
            "total_games_line":  "odds_total_games_line",
            "total_games_over":  "odds_total_games_over",
            "total_games_under": "odds_total_games_under",
            "set1_games_line":   "odds_set1_games_line",
            "set1_games_over":   "odds_set1_games_over",
            "set1_games_under":  "odds_set1_games_under",
        }
        for odds_key, model_field in odds_field_map.items():
            val = odds.get(odds_key)
            if val is not None:
                setattr(match, model_field, val)
                update_fields.append(model_field)

        if update_fields:
            match.save(update_fields=update_fields)

        return match, is_new

    def _update_result_from_fixture(self, match, fixture):
        """
        Atualiza resultado de uma partida finalizada.
        Lê scores.result e chama set_result(), que propaga is_correct.
        """
        if match.status == Match.Status.COMPLETED:
            return False

        scores = (fixture.get("scores") or {}).get("result") or {}
        p1_score = scores.get("participant1Score")
        p2_score = scores.get("participant2Score")

        if p1_score is None or p2_score is None:
            return False

        try:
            p1_score = int(p1_score)
            p2_score = int(p2_score)
        except (TypeError, ValueError):
            return False

        winner = match.player_1 if p1_score > p2_score else match.player_2
        score_str = f"{p1_score}-{p2_score}"
        match.set_result(winner, score_str)
        return True

    def _get_or_create_player(self, name):
        player, _ = Player.objects.get_or_create(
            name=name,
            defaults={"current_atp_rank": None},
        )
        return player

    @staticmethod
    def _infer_surface(tournament_name):
        name_lower = str(tournament_name).lower()
        for keyword in _CLAY_KEYWORDS:
            if keyword in name_lower:
                return Match.Surface.CLAY
        for keyword in _GRASS_KEYWORDS:
            if keyword in name_lower:
                return Match.Surface.GRASS
        if "clay" in name_lower:
            return Match.Surface.CLAY
        if "grass" in name_lower:
            return Match.Surface.GRASS
        return Match.Surface.HARD

    @staticmethod
    def _try_make_prediction(match):
        try:
            from ml.predictor import make_prediction, XGB_AVAILABLE
            if XGB_AVAILABLE:
                make_prediction(match)
        except Exception as e:
            logger.exception("Falha ao gerar predição para %s: %s", match, e)
