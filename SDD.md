# SDD Técnico — Pipeline Completo com PostgreSQL + Deploy Render
## Palpite-Tênis

**Data:** 2026-04-28  
**Objetivo:** Tornar o pipeline de ingestão, predição e UI totalmente funcional em produção com banco PostgreSQL e deploy automatizado no Render.  
**Branch base:** `feature/landing`

---

## Visão geral da arquitetura alvo

```
Render Cron Job (diário 07:00)
    └── python manage.py import_matches
            ├── OddsAPIService.import_today_matches()
            │       ├── GET /fixtures/today (OddsAPI)
            │       ├── GET /fixtures/odds/main (OddsAPI)
            │       └── Cria/atualiza Match + Player no PostgreSQL
            └── _try_make_prediction(match)
                    └── TennisPredictor.predict() → MLPrediction salva

Render Web Service (gunicorn)
    └── Django app
            ├── /predictions/matches/  → lista partidas + value bets
            ├── /predictions/          → dashboard IA vs usuário
            └── /predictions/api/predict/ → salva UserPrediction (AJAX)

PostgreSQL (Render Managed DB)
    └── Tabelas: matches_match, players_player, predictions_mlprediction,
                 predictions_userprediction, auth_user, ...
```

---

## TASK-01 · Configurar PostgreSQL com `dj-database-url`

**Prioridade:** P0 (bloqueador de deploy)  
**Estimativa:** 30 min  
**Arquivos:** `config/settings.py`, `requirements.txt`

### O que fazer

1. Instalar dependências:
   ```
   dj-database-url==2.2.0
   psycopg2-binary==2.9.9
   ```

2. Substituir bloco `DATABASES` em `config/settings.py`:
   ```python
   import dj_database_url

   DATABASES = {
       'default': dj_database_url.config(
           default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
           conn_max_age=600,
           conn_health_checks=True,
       )
   }
   ```

3. No Render, definir variável de ambiente `DATABASE_URL` com a connection string PostgreSQL (formato `postgres://user:pass@host:5432/db`).

### Critérios de aceite
- [ ] `python manage.py migrate` funciona com `DATABASE_URL` apontando para PostgreSQL local ou Render
- [ ] `DATABASE_URL` não definida → cai para SQLite (dev local intacto)
- [ ] Não há `db.sqlite3` sendo criado no Render

---

## TASK-02 · Configurar static files com Whitenoise

**Prioridade:** P0 (bloqueador de deploy — `collectstatic` falha sem `STATIC_ROOT`)  
**Estimativa:** 20 min  
**Arquivos:** `config/settings.py`, `requirements.txt`

### O que fazer

1. Instalar:
   ```
   whitenoise==6.7.0
   ```

2. Em `config/settings.py`:
   ```python
   STATIC_ROOT = BASE_DIR / 'staticfiles'
   STATIC_URL = '/static/'
   STATICFILES_DIRS = [BASE_DIR / 'static']

   STORAGES = {
       "staticfiles": {
           "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
       },
   }
   ```

3. Adicionar Whitenoise ao MIDDLEWARE (posição 2, após `SecurityMiddleware`):
   ```python
   MIDDLEWARE = [
       'django.middleware.security.SecurityMiddleware',
       'whitenoise.middleware.WhiteNoiseMiddleware',  # aqui
       ...
   ]
   ```

4. Adicionar `staticfiles/` ao `.gitignore`.

### Critérios de aceite
- [ ] `python manage.py collectstatic --noinput` executa sem erros
- [ ] Arquivos CSS/JS carregam em `DEBUG=False`

---

## TASK-03 · Criar `build.sh` e `render.yaml`

**Prioridade:** P0 (necessário para deploy automatizado)  
**Estimativa:** 30 min  
**Arquivos:** `build.sh` (novo), `render.yaml` (novo)

### `build.sh`

```bash
#!/usr/bin/env bash
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput
```

Tornar executável: `chmod +x build.sh`

### `render.yaml`

```yaml
services:
  - type: web
    name: palpite-tenis
    runtime: python
    buildCommand: "./build.sh"
    startCommand: "gunicorn config.wsgi:application --workers 2 --timeout 120"
    envVars:
      - key: SECRET_KEY
        generateValue: true
      - key: DEBUG
        value: "false"
      - key: ALLOWED_HOSTS
        value: ".onrender.com"
      - key: DATABASE_URL
        fromDatabase:
          name: palpite-tenis-db
          property: connectionString
      - key: ODDSAPI_KEY
        sync: false
      - key: VALUE_BET_THRESHOLD
        value: "0.55"

  - type: cron
    name: import-matches-daily
    runtime: python
    schedule: "0 10 * * *"  # 07:00 BRT = 10:00 UTC
    buildCommand: "./build.sh"
    startCommand: "python manage.py import_matches"
    envVars:
      - key: DATABASE_URL
        fromDatabase:
          name: palpite-tenis-db
          property: connectionString
      - key: ODDSAPI_KEY
        sync: false

databases:
  - name: palpite-tenis-db
    plan: free
```

### Critérios de aceite
- [ ] `render.yaml` detectado automaticamente pelo Render no push
- [ ] Cron job aparece no painel do Render
- [ ] Build passa sem erros manuais

---

## TASK-04 · Ajustar `settings.py` para produção segura

**Prioridade:** P0  
**Estimativa:** 20 min  
**Arquivo:** `config/settings.py`

### O que fazer

Adicionar bloco de segurança para produção:

```python
# Segurança — ativo apenas fora do DEBUG
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 3600
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
```

Adicionar `STATIC_ROOT` (ver TASK-02).

Adicionar configuração de logging:

```python
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'verbose',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': 'INFO',
    },
    'loggers': {
        'apps.matches': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'ml': {
            'handlers': ['console'],
            'level': 'WARNING',
            'propagate': False,
        },
    },
}
```

### Critérios de aceite
- [ ] `SECRET_KEY` não tem valor padrão inseguro — `os.getenv("SECRET_KEY")` sem fallback, levanta erro se ausente
- [ ] `DEBUG=False` em produção não serve arquivos estáticos pelo Django
- [ ] Logs aparecem no painel do Render com timestamps

---

## TASK-05 · Corrigir `TennisPredictor` duplicado (BUG-001)

**Prioridade:** P1 (não impede deploy, mas causa confusão futura)  
**Estimativa:** 10 min  
**Arquivo:** `ml/predictor.py`

### O que fazer

Remover as linhas 25–57 (primeira definição incompleta de `TennisPredictor`).  
Manter apenas a definição completa que começa na linha 58.

### Critérios de aceite
- [ ] Apenas uma definição de `TennisPredictor` no arquivo
- [ ] `python -c "from ml.predictor import get_predictor"` executa sem erros

---

## TASK-06 · Adicionar `timeout` e logging ao `OddsAPIService`

**Prioridade:** P1  
**Estimativa:** 30 min  
**Arquivo:** `apps/matches/services.py`

### O que fazer

1. Adicionar `timeout=15` em `_get()`:
   ```python
   response = requests.get(url, headers=self.headers, params=params or {}, timeout=15)
   ```

2. Mover `HEADERS` de atributo de classe para `__init__`:
   ```python
   def __init__(self):
       self._market_cache: dict = {}
       self.headers = {
           "x-rapidapi-key": settings.ODDSAPI_KEY,
           "x-rapidapi-host": "odds-api1.p.rapidapi.com",
       }
   ```

3. Substituir todos os `print()` por `logger`:
   ```python
   import logging
   logger = logging.getLogger(__name__)
   
   # em _get_odds_batch:
   logger.warning("Falha ao buscar odds para chunk %d: %s", i, e)
   
   # em _try_make_prediction:
   logger.exception("Falha ao gerar predição para %s", match)
   ```

### Critérios de aceite
- [ ] Nenhum `print()` em `services.py`
- [ ] Timeout de 15s configurado
- [ ] Logs aparecem no nível correto (warning/error)

---

## TASK-07 · Mover geração de predições ML para o command, não a view

**Prioridade:** P1 (performance — BUG-007)  
**Estimativa:** 45 min  
**Arquivos:** `apps/predictions/views.py`, `apps/matches/management/commands/import_matches.py`

### O que fazer

**Em `apps/matches/services.py`:** Garantir que `_try_make_prediction()` seja chamado para todos os fixtures `PRE_GAME` novos (já funciona) e também para `IN_PROGRESS` sem predição.

**Em `apps/predictions/views.py`:** Remover o bloco de geração de predição do loop em `matches_list_view`:
```python
# REMOVER:
if not ml_prediction and m.status == Match.Status.SCHEDULED and XGB_AVAILABLE:
    try:
        ml_prediction = make_prediction(m)
    except Exception:
        ml_prediction = None
```

A view passa a ser **somente leitura** — se não há predição, exibe `None` sem gerar.

### Critérios de aceite
- [ ] `matches_list_view` não faz nenhuma escrita no banco
- [ ] Tempo de resposta da página de partidas < 500ms com 100 partidas

---

## TASK-08 · Corrigir `set_result()` com `transaction.atomic()` (BUG-013)

**Prioridade:** P1  
**Estimativa:** 15 min  
**Arquivo:** `apps/matches/models.py`

### O que fazer

```python
from django.db import transaction

def set_result(self, winner, score):
    from django.utils import timezone
    with transaction.atomic():
        self.winner = winner
        self.score = score
        self.status = self.Status.COMPLETED
        self.completed_at = timezone.now()
        self.save()
        self._update_predictions()
```

E usar `bulk_update` em `_update_predictions()`:
```python
def _update_predictions(self):
    preds = list(self.user_predictions.all())
    for p in preds:
        p.is_correct = (p.predicted_winner == self.winner)
    if preds:
        UserPrediction.objects.bulk_update(preds, ['is_correct'])

    if hasattr(self, 'ml_prediction'):
        self.ml_prediction.is_correct = (self.ml_prediction.predicted_winner == self.winner)
        self.ml_prediction.save(update_fields=['is_correct'])
```

### Critérios de aceite
- [ ] Chamada a `set_result()` é atômica
- [ ] Com 50 UserPredictions, gera 1 bulk UPDATE em vez de 50

---

## TASK-09 · Adicionar indexes ao modelo `Match` e migration

**Prioridade:** P2  
**Estimativa:** 15 min  
**Arquivo:** `apps/matches/models.py`

### O que fazer

```python
class Meta:
    ordering = ['-scheduled_date']
    verbose_name = 'Partida'
    verbose_name_plural = 'Partidas'
    indexes = [
        models.Index(fields=['status', 'scheduled_date']),
    ]
```

Gerar e aplicar migration:
```bash
python manage.py makemigrations matches
python manage.py migrate
```

### Critérios de aceite
- [ ] Migration `0005_match_indexes` criada e aplicada
- [ ] `EXPLAIN ANALYZE` no PostgreSQL mostra Index Scan para query com `WHERE status = 'SCH' ORDER BY scheduled_date`

---

## TASK-10 · Mapear superfície por nome de torneio (BUG-010)

**Prioridade:** P2  
**Estimativa:** 30 min  
**Arquivo:** `apps/matches/services.py`

### O que fazer

```python
_CLAY_KEYWORDS = frozenset([
    "roland garros", "monte-carlo", "monte carlo", "madrid",
    "barcelona", "rome", "hamburg", "geneva", "lyon", "bucharest",
    "estoril", "marrakech", "munich", "houston", "belgrade"
])
_GRASS_KEYWORDS = frozenset([
    "wimbledon", "queen's club", "queens club", "halle",
    "eastbourne", "nottingham", "s-hertogenbosch", "mallorca"
])

@staticmethod
def _infer_surface(tournament_name):
    name_lower = str(tournament_name).lower()
    for keyword in _CLAY_KEYWORDS:
        if keyword in name_lower:
            return Match.Surface.CLAY
    for keyword in _GRASS_KEYWORDS:
        if keyword in name_lower:
            return Match.Surface.GRASS
    return Match.Surface.HARD
```

### Critérios de aceite
- [ ] "Roland Garros 2026" → `CLAY`
- [ ] "Wimbledon 2026" → `GRASS`
- [ ] "Australian Open 2026" → `HARD`

---

## TASK-11 · Configurar `gunicorn` e `requirements.txt`

**Prioridade:** P0  
**Estimativa:** 15 min  
**Arquivo:** `requirements.txt`

### O que adicionar

```
gunicorn==22.0.0
dj-database-url==2.2.0
psycopg2-binary==2.9.9
whitenoise==6.7.0
python-dotenv==1.0.1
```

Verificar se todas as dependências de ML estão presentes:
```
xgboost>=2.0
numpy>=1.26
scikit-learn>=1.4
```

### Critérios de aceite
- [ ] `pip install -r requirements.txt` sem erros
- [ ] `gunicorn config.wsgi:application` sobe localmente

---

## TASK-12 · Persistir modelo ML no deploy (arquivo `best_final_xgb_model.json`)

**Prioridade:** P1  
**Estimativa:** 1 hora  
**Arquivos:** `ml/predictor.py`, `.gitignore`

### Problema

O Render usa deploy imutável — arquivos não versionados no git não persistem entre deploys. O modelo `best_final_xgb_model.json` precisa estar acessível.

### Opção A — Versionar no git (mais simples, recomendado se arquivo < 100MB)

1. Remover `best_final_xgb_model.json` do `.gitignore` se estiver lá
2. Adicionar ao git: `git add best_final_xgb_model.json`
3. O modelo vai no repositório e estará disponível no deploy automaticamente

### Opção B — Render Persistent Disk (se arquivo > 100MB)

1. Adicionar Persistent Disk ao serviço web no `render.yaml`:
   ```yaml
   disk:
     name: model-storage
     mountPath: /opt/models
     sizeGB: 1
   ```
2. Atualizar `MODEL_PATH` no predictor:
   ```python
   MODEL_PATH = Path(os.getenv("MODEL_DIR", settings.BASE_DIR)) / 'best_final_xgb_model.json'
   ```
3. Fazer upload manual do modelo uma única vez via Render Shell

### Critérios de aceite
- [ ] `python -c "from ml.predictor import get_predictor; p = get_predictor(); print('ok')"` funciona no Render
- [ ] Após novo deploy, modelo ainda carrega sem erro

---

## TASK-13 · Adicionar validação de `confidence` no POST (BUG-009)

**Prioridade:** P2  
**Estimativa:** 10 min  
**Arquivo:** `apps/predictions/views.py`

### O que fazer

```python
try:
    confidence = min(max(float(request.POST.get('confidence', 0.5)), 0.5), 1.0)
except (TypeError, ValueError):
    confidence = 0.5
```

### Critérios de aceite
- [ ] POST com `confidence=abc` retorna palpite salvo com `confidence=0.5` (sem HTTP 500)

---

## TASK-14 · Variáveis de ambiente — `.env.example` e validação no startup

**Prioridade:** P1  
**Estimativa:** 20 min  
**Arquivos:** `.env.example` (novo), `config/settings.py`

### Criar `.env.example`

```
SECRET_KEY=django-insecure-change-me-in-production
DEBUG=true
ALLOWED_HOSTS=localhost,127.0.0.1
DATABASE_URL=sqlite:///db.sqlite3
ODDSAPI_KEY=your-rapidapi-key-here
VALUE_BET_THRESHOLD=0.55
SIMULATION_STAKE=10
```

### Validação no `settings.py`

```python
if not DEBUG and not SECRET_KEY:
    raise ValueError("SECRET_KEY must be set in production")

if not DEBUG and SECRET_KEY == "django-insecure-change-me-in-production":
    raise ValueError("Replace default SECRET_KEY before deploying")
```

### Critérios de aceite
- [ ] `.env.example` commitado no repositório
- [ ] Deploy com `SECRET_KEY` padrão levanta erro explícito

---

## Checklist de deploy — ordem de execução

Execute as tasks nesta ordem para um deploy limpo:

```
[ ] TASK-11  — requirements.txt atualizado
[ ] TASK-01  — dj-database-url configurado
[ ] TASK-02  — Whitenoise + STATIC_ROOT
[ ] TASK-04  — settings.py produção + logging
[ ] TASK-03  — build.sh + render.yaml
[ ] TASK-05  — BUG-001 TennisPredictor duplicado
[ ] TASK-12  — modelo ML versionado/persistido
[ ] TASK-06  — timeout + logging no service
[ ] TASK-08  — set_result atomic + bulk_update
[ ] TASK-07  — view somente leitura
[ ] TASK-09  — indexes + migration 0005
[ ] TASK-13  — validação confidence
[ ] TASK-10  — mapeamento de superfície
[ ] TASK-14  — .env.example + validação startup
```

---

## Variáveis de ambiente necessárias no Render

| Variável | Obrigatória | Valor exemplo |
|---|---|---|
| `SECRET_KEY` | Sim | gerado pelo Render |
| `DEBUG` | Sim | `false` |
| `ALLOWED_HOSTS` | Sim | `.onrender.com` |
| `DATABASE_URL` | Sim | gerado pelo Render DB |
| `ODDSAPI_KEY` | Sim | chave RapidAPI |
| `VALUE_BET_THRESHOLD` | Não | `0.55` |
| `SIMULATION_STAKE` | Não | `10` |

---

## Estimativa total

| Grupo | Tasks | Tempo estimado |
|---|---|---|
| Bloqueadores de deploy (P0) | TASK-01, 02, 03, 04, 11 | ~2h |
| Bugs críticos (P1) | TASK-05, 06, 07, 08, 12 | ~2.5h |
| Melhorias (P2) | TASK-09, 10, 13, 14 | ~1.5h |
| **Total** | **14 tasks** | **~6h** |
