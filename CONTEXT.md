# Palpite-Tenis Context

Aplicacao Django para previsoes e acompanhamento diario de partidas ATP. O sistema coleta jogos e odds pela OddsAPI, gera predicoes com XGBoost, permite palpites de usuarios e envia relatorios operacionais diarios para um unico chat do Telegram.

Este documento descreve o estado atual do codigo apos a implementacao do pipeline diario Telegram.

## Estado atual

- `apps.matches` importa fixtures ATP, odds da Stake e resultados pela OddsAPI.
- `apps.predictions` guarda palpites de usuarios e predicoes ML por partida.
- `ml.predictor.make_prediction(match)` cria a `MLPrediction` idempotente usada por telas e relatorios.
- `apps.notifications` esta instalado e concentra o pipeline operacional Telegram.
- `DailyReportDelivery` registra tentativas, mensagens enviadas, resumo e erros para auditoria e idempotencia.
- `render.yaml` define o web service, um cron diario de importacao e os crons do pipeline Telegram.

## Pipeline operacional Telegram

O pipeline e operacional, nao uma feature de notificacao para todos os usuarios. A primeira versao envia mensagens para um unico chat configurado por ambiente.

### Previa diaria

Comando:

```bash
python manage.py send_daily_preview --attempt 1
python manage.py send_daily_preview --attempt 2
python manage.py send_daily_preview --attempt 3 --final-attempt
```

Fluxo real:

1. Verifica se ja existe `DailyReportDelivery` enviado para `(report_date, preview)`.
2. Se a data for hoje, executa `OddsAPIService.import_today_matches()`.
3. Executa `ensure_predictions_for_date(report_date)` para partidas agendadas sem predicao.
4. Monta o relatorio com `build_preview_report(report_date)`.
5. Se nao houver jogos com predicao em tentativa nao final, grava tentativa `skipped`.
6. Se a tentativa final ainda nao tiver jogos com predicao, envia uma mensagem operacional de falha/no-data.
7. Envia os chunks via `TelegramClient` e grava status `sent`.

O relatorio inclui partidas com `MLPrediction`, odds Winner quando disponiveis, edge e tags de `Alta confianca` e `Value bet`.

### Fechamento diario

Comando:

```bash
python manage.py send_daily_closing
```

Fluxo real:

1. Verifica se ja existe `DailyReportDelivery` enviado para `(report_date, closing)`.
2. Atualiza resultados com `refresh_results_for_date(report_date)`.
3. Monta o relatorio com `build_closing_report(report_date)`.
4. Envia os chunks via Telegram.
5. Grava IDs de mensagens, hash do payload e resumo.

O fechamento avalia somente o mercado Winner. Partidas pendentes, canceladas ou sem odd Winner ficam fora do P/L realizado.

### Reconciliacao silenciosa

Comando:

```bash
python manage.py reconcile_daily_results
```

Por padrao reconcilia a data local de ontem, nao envia Telegram e grava uma entrega `reconciliation` com `summary={"imported": ..., "updated": ...}`.

### Teste Telegram

```bash
python manage.py telegram_test
python manage.py telegram_test --dry-run
```

Valida a configuracao `TELEGRAM_BOT_TOKEN` e `TELEGRAM_CHAT_ID`.

## Agenda Render

Render usa UTC. Em `America/Sao_Paulo` (BRT, UTC-3):

| Cron Render | Horario BRT | Comando |
|---|---:|---|
| `0 10 * * *` | 07:00 | `python manage.py import_matches` |
| `0 8 * * *` | 05:00 | `python manage.py send_daily_preview --attempt 1` |
| `30 8 * * *` | 05:30 | `python manage.py send_daily_preview --attempt 2` |
| `0 9 * * *` | 06:00 | `python manage.py send_daily_preview --attempt 3 --final-attempt` |
| `30 23 * * *` | 20:30 | `python manage.py send_daily_closing` |
| `0 4 * * *` | 01:00 | `python manage.py reconcile_daily_results` |

## Variaveis de ambiente

```env
SECRET_KEY=<django-secret>
DEBUG=true
ALLOWED_HOSTS=localhost,127.0.0.1
DATABASE_URL=sqlite:///db.sqlite3
ODDSAPI_KEY=<chave-oddsapi-rapidapi>
VALUE_BET_THRESHOLD=0.55
SIMULATION_STAKE=10
HIGH_CONFIDENCE_THRESHOLD=0.65
VALUE_BET_EDGE_THRESHOLD=0.05
TELEGRAM_BOT_TOKEN=<token-do-bot>
TELEGRAM_CHAT_ID=<chat-id-operacional>
```

`python-dotenv` carrega `.env` via `config/settings.py`. Segredos devem ficar em ambiente, nunca hardcoded.

## Regras de calculo

**Alta confianca**:
Predicao em que a probabilidade do vencedor previsto e maior ou igual a `HIGH_CONFIDENCE_THRESHOLD`.

**Value bet**:
Predicao em que o edge e maior ou igual a `VALUE_BET_EDGE_THRESHOLD`.

**Edge**:

```text
edge = model_probability - (1 / decimal_odd)
```

**P/L simulado**:

```text
acerto = (odd - 1) * SIMULATION_STAKE
erro = -SIMULATION_STAKE
```

## Glossario

**Previa diaria**:
Resumo enviado pela manha com partidas ATP do dia, odds disponiveis e predicoes do modelo.
_Avoid_: Relatorio da manha, newsletter, notificacao de jogos

**Fechamento diario**:
Resumo enviado no fim do dia com resultados das partidas, acertos/erros do modelo e desempenho simulado.
_Avoid_: Resultado do dia, relatorio final, resumo noturno

**Reconciliacao silenciosa**:
Atualizacao tardia de resultados sem envio de Telegram, usada para manter banco e dashboards consistentes.
_Avoid_: Reenvio de fechamento, retificacao publica

**Destinatario operacional**:
Pessoa ou chat unico que recebe mensagens operacionais da pipeline, independente dos usuarios cadastrados na aplicacao.
_Avoid_: Usuario, assinante, cliente

**Melhor entrada**:
Partida da previa diaria em que a predicao do modelo atende ao corte configurado de confianca ou valor esperado.
_Avoid_: Aposta certa, pick, sugestao garantida

**Alta confianca**:
Melhor entrada em que a probabilidade do vencedor previsto pelo modelo esta acima do corte configurado.
_Avoid_: Favorito, certeza, jogo seguro

**Value bet**:
Melhor entrada em que a probabilidade estimada pelo modelo supera a probabilidade implicita da odd por uma margem configurada.
_Avoid_: Odd boa, aposta de valor sem margem

**Mercado Winner**:
Mercado em que o resultado avaliado e apenas o vencedor final da partida.
_Avoid_: Resultado completo, mercados de set, totais de games

**Partida pendente**:
Partida incluida no fechamento diario que ainda nao possui resultado final no momento do envio.
_Avoid_: Erro, jogo ignorado, partida perdida

**Envio diario**:
Registro de uma tentativa de entregar previa, fechamento ou reconciliacao ao destinatario operacional.
_Avoid_: Log tecnico, notificacao generica, mensagem solta

**Stake simulada**:
Valor fixo usado para calcular desempenho financeiro hipotetico das predicoes no fechamento diario.
_Avoid_: Valor apostado real, banca, exposicao real

**Resultado geral do ML**:
Desempenho do modelo considerando stake simulada em todos os jogos com predicao e odd Winner disponivel.
_Avoid_: Resultado das melhores entradas, desempenho real

**Resultado melhores entradas**:
Desempenho do modelo considerando stake simulada apenas nas melhores entradas do dia.
_Avoid_: Resultado geral, desempenho real

## Lacunas conhecidas

- Nao existe pipeline automatico para ranking, ELO e estatisticas dos jogadores.
- `ensure_predictions_for_date()` preenche defaults basicos para jogadores sem dados suficientes, o que preserva o fluxo mas limita qualidade da predicao.
- A OddsAPI no plano gratuito limita historico; reconciliacoes de dias anteriores podem nao retornar tudo.
- O pipeline Telegram e operacional para um chat unico; nao ha assinaturas por usuario.
- Nao ha Celery/Beat ou worker de fila; a agenda esta em Render Cron.
