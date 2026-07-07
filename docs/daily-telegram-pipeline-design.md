# Daily Telegram Pipeline Design

## Goal

Operate a daily ATP pipeline that imports matches, generates ML predictions, sends a morning Telegram preview to one operational recipient, refreshes results, sends an evening closing report, and reconciles late results silently.

This is not a user-facing notification product. The implemented version serves a single operational Telegram chat.

## Implementation Status

Implemented in `apps.notifications`:

- `DailyReportDelivery` model for idempotency and audit.
- `TelegramClient` using the Telegram Bot API through `requests`.
- Report calculations for predicted winner probability, implied probability, edge, best-entry flags, and simulated P/L.
- Message formatting and chunking below the Telegram limit without splitting match blocks.
- Preview and closing report builders.
- Management commands:
  - `send_daily_preview`
  - `send_daily_closing`
  - `reconcile_daily_results`
  - `telegram_test`
- Render cron schedules for preview retries, closing, and silent reconciliation.
- Tests under `apps/notifications/tests/` covering calculations, formatting, reports, commands, Render config, and an end-to-end mocked pipeline.

Related corrections also landed:

- `update_results.py` now uses `OddsAPIService.import_results_for_date()` instead of the legacy `FlashscoreService`.
- `config/settings.py` exposes Telegram, threshold, and simulation-stake settings from environment variables.
- `.env.example` documents the new settings.

## Scope

Implemented scope:

- Telegram delivery to one configured chat.
- Morning preview for ATP matches on the report date that have an `MLPrediction`.
- Final `Melhores entradas` section in the preview.
- Evening closing report for the Winner market only.
- Simulated profit/loss with configurable stake, default R$10.
- Persistent delivery records for idempotency and audit.
- Render cron schedules for preview retries, closing, and silent reconciliation.

Out of scope:

- Notifications for all application users.
- Per-user subscriptions or notification preferences.
- Betting execution.
- Predictions for set-winner or total-games markets.
- Automatic player ranking/ELO/statistics pipeline.
- Celery/Beat or queue workers.

## App Boundary

`apps.notifications` owns operational delivery.

Responsibilities:

- Telegram API client.
- Delivery/audit model.
- Report calculations.
- Report builders.
- Message formatting and chunking.
- Management commands that orchestrate import, prediction, reporting, and delivery.

Dependencies point inward from notifications to existing domain apps:

- `notifications` depends on `matches` and `predictions`.
- `matches` and `predictions` do not depend on `notifications`.

## Configuration

Recipient settings:

- `TELEGRAM_BOT_TOKEN`
- `TELEGRAM_CHAT_ID`

Report settings:

- `HIGH_CONFIDENCE_THRESHOLD`, default `0.65`
- `VALUE_BET_EDGE_THRESHOLD`, default `0.05`
- `SIMULATION_STAKE`, default `10`

`VALUE_BET_THRESHOLD` remains available for existing application behavior, but the Telegram pipeline uses the explicit daily-report edge threshold.

## Data Model

### `DailyReportDelivery`

Implemented fields:

- `report_date`
- `report_type`: `preview`, `closing`, `reconciliation`, `failure`
- `status`: `pending`, `sent`, `skipped`, `failed`
- `attempt`
- `final_attempt`
- `sent_at`
- `telegram_chat_id`
- `telegram_message_ids`
- `payload_hash`
- `summary`
- `error_message`
- `created_at`
- `updated_at`

Indexes:

- `report_date`
- `report_type`
- `status`

Idempotency:

- A conditional unique constraint prevents more than one `sent` delivery for the same `(report_date, report_type)`.
- Failed and skipped attempts do not block a later successful send.
- The model manager exposes `sent_exists(report_date, report_type)` for command guards.

Note: `report_type="failure"` exists in the enum, but the current final no-data preview records a sent `preview` row with `summary.reason="final_no_predicted_matches"`.

## Morning Preview

Command:

```bash
python manage.py send_daily_preview [--date YYYY-MM-DD] [--attempt N] [--final-attempt] [--dry-run]
```

Flow:

1. Guard against an already sent preview for the report date.
2. If `report_date` is today, run `OddsAPIService.import_today_matches()`.
3. Run `ensure_predictions_for_date(report_date)`.
4. Build the preview with `build_preview_report(report_date)`.
5. If no predicted matches exist and this is not the final attempt, record `status="skipped"` and exit without Telegram delivery.
6. If no predicted matches exist on the final attempt, send one operational no-data message.
7. Send message chunks through `TelegramClient`.
8. Record delivery with `status="sent"`, message IDs, payload hash, and summary.

Preview report rules:

- Uses local dates in `America/Sao_Paulo`.
- Queries matches by `scheduled_date` inside the local day.
- Renders only matches that have `MLPrediction`.
- Counts matches without prediction separately.
- Counts missing Winner odds separately.
- Sorts by scheduled local time and id.
- Adds `Melhores entradas` from high-confidence and value-bet matches.

Each rendered match includes:

- Local time.
- Tournament and round.
- Player 1 vs Player 2.
- Predicted winner.
- ML probability for the predicted winner.
- Winner odd for the predicted winner, when available.
- Edge, when available.
- Tags: `Alta confianca`, `Value bet`.

## Evening Closing

Command:

```bash
python manage.py send_daily_closing [--date YYYY-MM-DD] [--dry-run]
```

Flow:

1. Guard against an already sent closing for the report date.
2. Refresh results with `refresh_results_for_date(report_date)`.
3. Build the closing report with `build_closing_report(report_date)`.
4. Send message chunks through `TelegramClient`.
5. Record delivery with `status="sent"`, message IDs, payload hash, and summary.

Closing report rules:

- Evaluates only the Winner market.
- Includes only matches that have `MLPrediction` in metrics.
- Counts completed, pending, cancelled, and missing Winner odds.
- Calculates general ML accuracy for completed predicted matches.
- Calculates best-entry accuracy for completed best entries.
- Calculates simulated P/L for all completed predicted matches with Winner odd.
- Calculates simulated P/L for completed best entries with Winner odd.
- Renders pending matches in a separate section.

Pending, cancelled, and missing-odd matches are excluded from realized P/L.

## Silent Reconciliation

Command:

```bash
python manage.py reconcile_daily_results [--date YYYY-MM-DD]
```

Flow:

1. Defaults to local yesterday when `--date` is omitted.
2. Guard against an already sent reconciliation row for the report date.
3. Refresh results with `refresh_results_for_date(report_date)`.
4. Do not call Telegram.
5. Record a `reconciliation` delivery row with imported/updated counts.

This keeps dashboards consistent without reopening the previous daily closing report.

## Telegram Client

`TelegramClient` sends messages through:

```text
https://api.telegram.org/bot<TOKEN>/sendMessage
```

Behavior:

- Reads `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` from settings by default.
- Uses `parse_mode="HTML"`.
- Disables web page previews.
- Uses a 10-second timeout.
- Raises `TelegramConfigurationError` when token/chat settings are missing.
- Raises `TelegramDeliveryError` when Telegram rejects a response with `ok=false`.
- Returns Telegram `message_id` for delivery audit.

The generated messages are currently plain-text safe even though the client uses Telegram HTML mode.

## Formatting and Chunking

The formatter uses `MessageBlock(title, lines)`.

Rules:

- `TELEGRAM_MESSAGE_LIMIT = 3900`.
- The report title and summary open the first chunk.
- Logical match blocks are appended without splitting.
- If a block alone exceeds the limit, formatting raises `ValueError`.
- Messages avoid emojis and use dry operational language.

## Calculations

The predicted winner probability is selected from `MLPrediction.probability_player_1` or `probability_player_2` according to `predicted_winner_id`.

The relevant Winner odd is:

- `match.odds_player_1` when the predicted winner is player 1.
- `match.odds_player_2` when the predicted winner is player 2.

Value bet calculation:

```text
implied_probability = 1 / decimal_odd
edge = model_probability - implied_probability
```

Best entry:

```text
is_high_confidence = model_probability >= HIGH_CONFIDENCE_THRESHOLD
is_value_bet = edge is not null and edge >= VALUE_BET_EDGE_THRESHOLD
is_best_entry = is_high_confidence or is_value_bet
```

Simulated P/L:

```text
correct prediction = (odd - 1) * SIMULATION_STAKE
incorrect prediction = -SIMULATION_STAKE
pending/cancelled/missing odd = excluded
```

## Prediction Robustness

`ensure_predictions_for_date(report_date)` handles scheduled matches for the local day.

Behavior:

- Skips matches that already have `ml_prediction`.
- Fills minimal player defaults when required:
  - `age=25`
  - `height_cm=180`
  - `current_atp_rank=100`
  - `current_elo=1500`
- Calls `ml.predictor.make_prediction(match)`.
- Logs prediction failures per match and continues.

This keeps the operational pipeline moving, but prediction quality still depends on better player enrichment.

## Result Refresh

`refresh_results_for_date(report_date)` delegates to `OddsAPIService.import_results_for_date(report_date)`.

Rules:

- For today, it uses `import_today_matches()` because the free OddsAPI plan is limited for historical finished fixtures.
- For other dates, it calls `import_historical_matches(start_ts, end_ts)`.
- `Match.set_result(winner, score)` updates match status and propagates `is_correct` to ML and user predictions.

## Render Cron Schedule

Render cron uses UTC. With `America/Sao_Paulo` at UTC-3:

| Service | Schedule | BRT | Command |
|---|---:|---:|---|
| `telegram-preview-retry-1` | `0 8 * * *` | 05:00 | `python manage.py send_daily_preview --attempt 1` |
| `telegram-preview-retry-2` | `30 8 * * *` | 05:30 | `python manage.py send_daily_preview --attempt 2` |
| `telegram-preview-final` | `0 9 * * *` | 06:00 | `python manage.py send_daily_preview --attempt 3 --final-attempt` |
| `telegram-daily-closing` | `30 23 * * *` | 20:30 | `python manage.py send_daily_closing` |
| `telegram-silent-reconciliation` | `0 4 * * *` | 01:00 | `python manage.py reconcile_daily_results` |

`render.yaml` also keeps `import-matches-daily` at `0 10 * * *` UTC / 07:00 BRT running `python manage.py import_matches`.

## Failure Behavior

Expected behavior:

- Missing Telegram settings raise a command error and create a failed delivery row for preview/closing delivery attempts.
- Telegram API rejection creates a failed delivery row for preview/closing delivery attempts.
- Early preview attempts with no predicted matches create a skipped delivery row.
- Final preview attempt with no predicted matches sends one operational no-data message and records a sent preview row.
- Per-match prediction failures are logged and do not abort the whole prediction pass.

Current caveat:

- OddsAPI failures during import/result refresh happen before the Telegram delivery try/except in the commands, so they can fail the command without a `DailyReportDelivery(status="failed")` audit row.
- Formatting failures such as an oversized single block are not currently converted into failed delivery rows.

## Testing Coverage

The notification test suite covers:

- Legacy `update_results` replacement with OddsAPI.
- App installation.
- Delivery model idempotency.
- Telegram client behavior.
- Edge, best-entry, and P/L calculations.
- Message chunking.
- Preview report output.
- Closing report output.
- Preview command retry/no-data behavior.
- Closing command idempotency and pending handling.
- Silent reconciliation command.
- Render cron configuration.
- End-to-end mocked preview and closing flows.

Representative command:

```bash
python manage.py test apps.notifications
```

## Open Risks

- Player stats are incomplete, so predictions may rely on fallback defaults.
- OddsAPI free-plan history limitations may prevent robust reconciliation for older dates.
- Render timezone conversion is manual and must stay documented when schedules change.
- The pipeline sends to one operational chat only; expanding to user subscriptions requires a separate product design.
- `import-matches-daily` may overlap conceptually with preview import, but idempotent fixture handling keeps this acceptable.
