# Bug Report — Palpite-Tênis

**Data:** 2026-04-28  
**Branch:** feature/landing  
**Revisão:** Auditoria completa pré-deploy

---

## CRÍTICOS — Quebram o sistema em produção

### BUG-001 · Classe `TennisPredictor` definida duas vezes
**Arquivo:** `ml/predictor.py` linhas 25–57 e 58–160  
**Impacto:** A primeira definição (linhas 25–57) está incompleta — o `model` property termina sem retornar o modelo carregado. Python sobrescreve silenciosamente com a segunda definição. Qualquer desenvolvedor que edite apenas a primeira cópia nunca terá efeito.  
**Reprodução:** Abrir `ml/predictor.py` e observar duas classes `TennisPredictor`.  
**Correção:** Remover linhas 25–57 inteiramente. Manter apenas a definição completa (linhas 58–160).

---

### BUG-002 · `requests.get()` sem timeout — pode travar indefinidamente
**Arquivo:** `apps/matches/services.py` linha 160  
```python
# ATUAL — sem timeout
response = requests.get(url, headers=self.HEADERS, params=params or {})

# CORRETO
response = requests.get(url, headers=self.HEADERS, params=params or {}, timeout=15)
```
**Impacto:** Se OddsAPI não responder, o processo Django trava eternamente. Em produção no Render, isso mata o worker por timeout do gunicorn sem log claro.

---

### BUG-003 · Sem `STATIC_ROOT` — `collectstatic` falha no deploy
**Arquivo:** `config/settings.py`  
**Impacto:** Render executa `python manage.py collectstatic` no build. Sem `STATIC_ROOT`, o comando falha e o deploy aborta.  
**Correção:**
```python
STATIC_ROOT = BASE_DIR / 'staticfiles'
```

---

### BUG-004 · Banco SQLite em produção
**Arquivo:** `config/settings.py` linhas 87–92  
**Impacto:** SQLite não suporta escritas concorrentes. Com mais de 1 worker gunicorn, qualquer import de partidas enquanto usuário acessa → `OperationalError: database is locked`.  
**Correção:** Suportar `DATABASE_URL` via `dj-database-url` (ver SDD TASK-01).

---

### BUG-005 · `HEADERS` avaliado no nível da classe com `settings.ODDSAPI_KEY`
**Arquivo:** `apps/matches/services.py` linhas 14–17  
```python
class OddsAPIService:
    HEADERS = {
        "x-rapidapi-key": settings.ODDSAPI_KEY,  # avaliado na definição da classe
        ...
    }
```
**Impacto:** Se o módulo for importado antes do Django estar totalmente configurado (ex: em testes ou scripts de migração), `settings.ODDSAPI_KEY` pode não existir. Em produção no Render, durante o `collectstatic` (que importa apps), pode crashar.  
**Correção:** Mover para `__init__` ou property lazy:
```python
def __init__(self):
    self._market_cache: dict = {}
    self.headers = {
        "x-rapidapi-key": settings.ODDSAPI_KEY,
        "x-rapidapi-host": "odds-api1.p.rapidapi.com",
    }
```
E usar `self.headers` em vez de `self.HEADERS` em `_get()`.

---

### BUG-006 · `_update_predictions()` executa N saves individuais (N+1 writes)
**Arquivo:** `apps/matches/models.py` linhas 103–110  
```python
for prediction in self.user_predictions.all():
    prediction.is_correct = (prediction.predicted_winner == self.winner)
    prediction.save(update_fields=['is_correct'])  # 1 UPDATE por predição
```
**Impacto:** Se 100 usuários apostaram na mesma partida, ao chamar `set_result()` dispara 100 UPDATEs individuais dentro de uma transação implícita.  
**Correção:**
```python
from django.db import models as db_models

correct_ids = [p.id for p in self.user_predictions.all() if p.predicted_winner == self.winner]
wrong_ids   = [p.id for p in self.user_predictions.all() if p.predicted_winner != self.winner]

self.user_predictions.filter(id__in=correct_ids).update(is_correct=True)
self.user_predictions.filter(id__in=wrong_ids).update(is_correct=False)
```

---

### BUG-007 · `make_prediction()` chamado dentro de loop de renderização de view
**Arquivo:** `apps/predictions/views.py` linhas 287–291  
```python
for m in page_obj:
    ml_prediction = getattr(m, 'ml_prediction', None)
    if not ml_prediction and m.status == Match.Status.SCHEDULED and XGB_AVAILABLE:
        ml_prediction = make_prediction(m)  # escrita no banco por match, dentro do loop
```
**Impacto:** Primeira vez que a página de partidas é acessada, dispara 1 `INSERT` no banco por partida agendada sem predição. Com 20 partidas na página, 20 escritas síncronas durante o request. Degrada tempo de resposta e pode causar timeout.  
**Correção:** Mover geração de predições para o `import_matches` command. A view só deve ler.

---

## MAIORES — Causam erros silenciosos / degradação

### BUG-008 · Erros de import de partidas engolidos silenciosamente
**Arquivo:** `apps/predictions/views.py` linha 36–40  
```python
try:
    service = OddsAPIService()
    service.import_today_matches()
except Exception:
    return  # SILENCIOSO — sem log, sem alerta
```
**Impacto:** Se a OddsAPI estiver fora, API key expirada, ou rate limit atingido, o usuário vê lista vazia de partidas sem nenhum aviso. Impossible de debugar em produção.  
**Correção:** Usar `logging.exception()` no bloco except.

---

### BUG-009 · `confidence` sem validação de tipo — crash com ValueError
**Arquivo:** `apps/predictions/views.py` linha 71  
```python
confidence = float(request.POST.get('confidence', 0.5))
```
**Impacto:** Se o POST enviar `confidence=abc` (qualquer string não-numérica), `float()` levanta `ValueError` não tratado → HTTP 500.  
**Correção:**
```python
try:
    confidence = float(request.POST.get('confidence', 0.5))
except (TypeError, ValueError):
    confidence = 0.5
```

---

### BUG-010 · Superfície inferida por substring do nome do torneio — frágil
**Arquivo:** `apps/matches/services.py` linhas 433–440  
```python
if "clay" in name_lower:
    return Match.Surface.CLAY
if "grass" in name_lower:
    return Match.Surface.GRASS
return Match.Surface.HARD  # default — inclui saibro, indoor, etc.
```
**Impacto:** Roland Garros, Monte Carlo, Madrid (todos saibro) → `HARD` porque o nome não contém "clay". Features do ML recebem superfície errada → predições imprecisas.  
**Correção:** Adicionar mapeamento explícito de torneios conhecidos:
```python
CLAY_TOURNAMENTS = {"roland garros", "monte-carlo", "madrid", "rome", "barcelona", "hamburg"}
GRASS_TOURNAMENTS = {"wimbledon", "queen's club", "halle", "eastbourne"}
```

---

### BUG-011 · `print()` em vez de `logging` em todo o serviço
**Arquivos:** `apps/matches/services.py` linhas 124, 193, 224, 449  
**Impacto:** Em produção no Render, `stdout` de `print()` não é capturado de forma estruturada. Erros críticos de API se perdem ou aparecem sem contexto (sem timestamp, sem nível, sem rastreamento).  
**Correção:** Usar `logging` padrão do Python:
```python
import logging
logger = logging.getLogger(__name__)

# Substituir print() por:
logger.warning("Falha ao buscar odds para chunk %d: %s", i, e)
logger.exception("Falha ao gerar predição para %s", match)
```

---

### BUG-012 · `chunk` passado como lista para `",".join()` — funciona mas type hint errado
**Arquivo:** `apps/matches/services.py` linha 186  
```python
chunk = fixture_ids[i: i + chunk_size]  # lista de ints
{"fixtureIds": ",".join(chunk), ...}    # join de ints → TypeError se não forem strings
```
**Impacto:** Se `fixture_ids` contiver inteiros (não strings), `",".join(chunk)` levanta `TypeError`. Depende do tipo retornado pela API.  
**Correção:**
```python
{"fixtureIds": ",".join(str(fid) for fid in chunk), ...}
```

---

### BUG-013 · `set_result()` sem `atomic()` — resultado parcialmente salvo se predição falhar
**Arquivo:** `apps/matches/models.py` linhas 89–99  
```python
def set_result(self, winner, score):
    self.winner = winner
    self.score = score
    self.status = self.Status.COMPLETED
    self.completed_at = timezone.now()
    self.save()              # commit 1
    self._update_predictions()  # commit 2..N — se falhar, match está COMPLETED sem predições atualizadas
```
**Impacto:** Se `_update_predictions()` lançar exceção, a partida fica `COMPLETED` mas `is_correct` das predições fica `NULL`.  
**Correção:**
```python
from django.db import transaction

def set_result(self, winner, score):
    with transaction.atomic():
        self.winner = winner
        self.score = score
        self.status = self.Status.COMPLETED
        self.completed_at = timezone.now()
        self.save()
        self._update_predictions()
```

---

## MENORES — Qualidade e manutenibilidade

### BUG-014 · `STAKE = 10` magic number hardcoded na view
**Arquivo:** `apps/predictions/views.py` linha 374  
**Correção:** Mover para `settings.py` como `SIMULATION_STAKE = float(os.getenv("SIMULATION_STAKE", "10"))`.

---

### BUG-015 · `import json` dentro de funções de view
**Arquivo:** `apps/predictions/views.py` linhas 105, 154, 243, 469  
**Impacto:** Nenhum em runtime, mas import dentro de função é antipadrão — dificulta linting e análise estática.  
**Correção:** Mover todos os `import json` para o topo do arquivo.

---

### BUG-016 · Sem indexes no modelo `Match`
**Arquivo:** `apps/matches/models.py`  
**Impacto:** Queries por `status`, `scheduled_date`, `fixture_id` fazem full table scan. Com 10.000+ partidas, impacto visível.  
**Correção:**
```python
class Meta:
    ordering = ['-scheduled_date']
    indexes = [
        models.Index(fields=['status', 'scheduled_date']),
        models.Index(fields=['fixture_id']),
    ]
```
`fixture_id` já tem `unique=True` que cria índice automaticamente no PostgreSQL, mas explícito no `Meta.indexes` facilita entendimento.

---

### BUG-017 · `_market_cache` não persiste entre requests
**Arquivo:** `apps/matches/services.py` linha 48  
**Impacto:** Cada request que instancia `OddsAPIService()` começa com cache vazio e refaz `GET /markets`. Em produção com múltiplos workers, isso multiplica chamadas desnecessárias à API.  
**Correção:** Usar cache do Django (`django.core.cache`) com TTL de 1 hora para os market definitions.

---

### BUG-018 · Sem `STATIC_ROOT` e sem Whitenoise
**Arquivo:** `config/settings.py`  
**Impacto:** Static files não servidos em produção sem nginx ou CDN.  
**Correção:** Adicionar `whitenoise` ao MIDDLEWARE (após `SecurityMiddleware`) e configurar `STATIC_ROOT`.

---

## Resumo por severidade

| Severidade | Quantidade | IDs |
|---|---|---|
| Crítico (quebra produção) | 7 | BUG-001 a BUG-007 |
| Maior (erros silenciosos) | 6 | BUG-008 a BUG-013 |
| Menor (qualidade) | 5 | BUG-014 a BUG-018 |
| **Total** | **18** | |
