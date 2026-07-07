# AGENTS.md — Palpite-Tênis

Aplicação Django que coleta partidas de tênis ATP via OddsAPI, gera predições com XGBoost e permite que usuários registrem palpites.

## Comandos essenciais

```bash
# Instalar dependências
pip install -r requirements.txt

# Rodar migrações
python manage.py migrate

# Servidor de desenvolvimento
python manage.py runserver

# Importar partidas ATP do dia atual (OddsAPI /fixtures/today + /fixtures/odds/main)
python manage.py import_matches

# Importar partidas finalizadas recentes (últimas N horas — limitado ao plano da API)
python manage.py import_historical --days 1

# Limpar todas as partidas do banco
python manage.py clear_matches

# Limpar apenas partidas legadas sem fixture_id (importadas pela API antiga Flashscore)
python manage.py clear_matches --legacy

# Shell Django
python manage.py shell
```

## Variáveis de ambiente (.env na raiz)

```
SECRET_KEY=<django-secret>
DEBUG=true
ALLOWED_HOSTS=localhost,127.0.0.1
ODDSAPI_KEY=<chave-oddsapi-rapidapi>
VALUE_BET_THRESHOLD=0.55
```

`python-dotenv` carrega o `.env` automaticamente via `config/settings.py`.

> **Atenção:** A chave da API está em `.mcp.json` como `x-api-key`. Mover para `.env` como `ODDSAPI_KEY`.

## Estrutura do projeto

```
apps/
  core/          Landing, cadastro, autenticação (EmailBackend), API AJAX de login
  players/       Modelo Player com atributos e estatísticas para o ML
  matches/       Modelo Match, OddsAPIService, management commands
  predictions/   UserPrediction, MLPrediction, views (dashboard, partidas, torneios), API de palpite
config/          settings, urls, wsgi, asgi
crawlers/        Crawlers async (Tennis Abstract) — dataset para treino offline
ml/              predictor.py (TennisPredictor + make_prediction), poc_features.py
notebooks/       Pipeline manual: limpeza, dataset, treino (executar em ordem: 0→1→2)
data/            CSVs gerados pelos crawlers e notebooks
models/          Artefatos de modelo (não usados diretamente — modelo ativo está na raiz)
templates/       Templates Django (base.html + predictions/)
static/          Arquivos estáticos
```

## Fonte de dados — OddsAPI (RapidAPI)

- **Host:** `odds-api1.p.rapidapi.com`
- **Base URL para chamadas diretas:** `https://odds-api1.p.rapidapi.com` (sem prefixo `/en/`)
  - O MCP proxy (`mcp.rapidapi.com`) adiciona `/en/` internamente — não usar em chamadas HTTP diretas
- **Auth:** headers `x-rapidapi-key` + `x-rapidapi-host`
- **Endpoints usados:**
  - `GET /fixtures/today?sportId=12` — partidas do dia
  - `GET /fixtures?sportId=12&statusId=2&from=TS&to=TS` — partidas finalizadas (plano gratuito: só hoje)
  - `GET /fixtures/odds/main?fixtureIds=...&bookmakers=stake` — odds dos 5 mercados
  - `GET /markets?marketIds=...` — definições de mercado (handicap)

### Mercados do bookmaker Stake para tênis

| marketId | Mercado | Campos no banco |
|---|---|---|
| 121 | Winner (resultado final) | `odds_player_1`, `odds_player_2` |
| 123 | 1º Set Vencedor | `odds_set1_p1`, `odds_set1_p2` |
| 125 | 2º Set Vencedor | `odds_set2_p1`, `odds_set2_p2` |
| ~1237 | Total Games O/U (mainLine) | `odds_total_games_line/over/under` |
| ~12269 | Total Games 1º Set O/U (mainLine) | `odds_set1_games_line/over/under` |

outcomeId do mercado Winner: `121` = participant1, `122` = participant2.

### Limitação do plano gratuito

`GET /fixtures?statusId=2` retorna apenas partidas finalizadas **hoje**. Não há acesso a dados históricos de dias anteriores.

## Migrations aplicadas

| App | Migration | O que fez |
|---|---|---|
| matches | 0001_initial | Criou Match |
| matches | 0002_match_odds_player_1_match_odds_player_2 | Adicionou odds_player_1/2 |
| matches | 0003_match_fixture_id | Adicionou fixture_id único (OddsAPI) |
| matches | 0004_match_all_odds_markets | Adicionou 10 campos para os 5 mercados stake |

Django usa seu próprio sistema de migrations (`makemigrations`/`migrate`). **Não usar Alembic** — Alembic é do SQLAlchemy/FastAPI.

## Modelo ML ativo

- Arquivo: `best_final_xgb_model.json` (raiz do projeto)
- Carregado via lazy load em `ml/predictor.py:TennisPredictor`
- Singleton acessado por `ml.predictor.get_predictor()`
- Features: diferenças (P1 − P2) de ranking ATP, ELO, idade, altura, win rates, aces, 1st serve, break points salvos, H2H

## URLs principais

| Path | View |
|---|---|
| `/` | Landing |
| `/login/` `/logout/` | Auth Django |
| `/predictions/` | Dashboard de performance IA vs usuário |
| `/predictions/matches/` | Lista paginada de partidas |
| `/predictions/match/<id>/` | Detalhe + palpite |
| `/predictions/tournaments/` | Estatísticas por torneio (acertividade + lucro ML) |
| `/predictions/api/predict/` | AJAX para salvar palpite |
| `/api/login/` | AJAX de login |

## Autenticação

Login aceita e-mail ou username via `apps.core.backends.EmailBackend`. `LOGIN_URL = 'login'` configurado em `settings.py`. Após login, redireciona para `/predictions/matches/`.

## Banco de dados

SQLite em desenvolvimento (`db.sqlite3`). Preparado para Postgres em produção via `psycopg2-binary`.

## Padrão de templates React

Páginas de lista/torneios usam React 18 + Babel Standalone + Tailwind CDN (dark theme, glassmorphism). Quando o template Django convive com JSX (que usa `{{ }}`), envolver o bloco React com `{% verbatim %}...{% endverbatim %}`, mantendo as variáveis Django (`{{ tournament_data|safe }}` etc.) fora do bloco verbatim.

## Lacunas conhecidas (não corrigir sem instrução explícita)

1. Não existe pipeline automático para atualizar ranking, ELO e estatísticas de jogadores.
2. Treinamento está apenas nos notebooks — sem script reprodutível `ml/train.py`.
3. Sem Celery/Beat para tarefas agendadas.
4. Sem Docker/CI/CD configurado.
5. Sem logging estruturado na ingestão e predição.
6. `import_historical` limitado a dados do dia atual (restrição do plano OddsAPI gratuito).

## Convenções

- Apps Django ficam em `apps/` com namespace `apps.<app>`.
- `settings.py` usa `os.getenv()` para todos os segredos — nunca hardcode.
- Predições ML criadas via `ml.predictor.make_prediction(match)` — idempotente.
- `match.set_result(winner, score)` propaga `is_correct` automaticamente para `MLPrediction` e `UserPrediction`.
- `fixture_id` é o identificador único de cada partida no OddsAPI — partidas sem `fixture_id` são legadas (Flashscore).
