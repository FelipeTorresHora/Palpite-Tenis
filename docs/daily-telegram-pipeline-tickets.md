# Daily Telegram Pipeline Tickets

## Correction Tickets

### TICKET-C01 - Replace legacy result update command

**Type**: correction

**Problem**:
`apps/matches/management/commands/update_results.py` imports `FlashscoreService`, but the current ingestion service is `OddsAPIService`.

**Implementation**:

- Replace `FlashscoreService` usage with OddsAPI-based result refresh.
- Prefer a date-aware method on `OddsAPIService` if needed.
- Keep the command name only if still useful; otherwise deprecate it in favor of `reconcile_daily_results`.
- Add tests that prove the command does not reference Flashscore.

**Acceptance Criteria**:

- `python manage.py update_results` does not fail due to missing `FlashscoreService`.
- Completed matches update `winner`, `score`, `status`, and prediction correctness.
- The command supports local date input or clearly documents its OddsAPI free-plan limitation.

### TICKET-C02 - Make prediction generation robust for existing matches

**Type**: correction

**Problem**:
`import_today_matches()` only attempts prediction for newly created scheduled matches. Existing scheduled matches without prediction can remain missing.

**Implementation**:

- Add a reusable service/helper to ensure predictions exist for all scheduled matches on a date.
- Use it from `generate_predictions` and future notification commands.
- Preserve idempotency: existing `MLPrediction` rows should not be duplicated.

**Acceptance Criteria**:

- Running the helper twice creates predictions only once.
- Existing scheduled matches without prediction get predictions.
- Errors per match are logged without aborting the whole batch.

### TICKET-C03 - Add explicit daily report settings

**Type**: correction

**Problem**:
The project has `VALUE_BET_THRESHOLD`, but the daily Telegram pipeline needs separate thresholds for confidence and edge.

**Implementation**:

- Add settings:
  - `HIGH_CONFIDENCE_THRESHOLD`, default `0.65`
  - `VALUE_BET_EDGE_THRESHOLD`, default `0.05`
  - `TELEGRAM_BOT_TOKEN`, default empty
  - `TELEGRAM_CHAT_ID`, default empty
- Update `.env.example`.
- Do not hardcode tokens or chat IDs.

**Acceptance Criteria**:

- Settings load from environment.
- Missing Telegram settings produce a clear command error.
- Existing behavior using `VALUE_BET_THRESHOLD` remains unchanged.

## Implementation Tickets

### TICKET-I01 - Create `apps.notifications`

**Type**: implementation

**Goal**:
Create the Django app boundary for operational report delivery.

**Implementation**:

- Add `apps.notifications`.
- Register it in `INSTALLED_APPS`.
- Add `apps/notifications/apps.py`.
- Add initial test package.

**Acceptance Criteria**:

- Django starts with the new app installed.
- `python manage.py makemigrations --check --dry-run` is clean after app setup or produces only expected migrations from later tickets.

### TICKET-I02 - Add `DailyReportDelivery` model

**Type**: implementation

**Goal**:
Persist delivery attempts for idempotency and audit.

**Implementation**:

- Add model with fields:
  - `report_date`
  - `report_type`
  - `status`
  - `attempt`
  - `final_attempt`
  - `sent_at`
  - `telegram_chat_id`
  - `telegram_message_ids`
  - `payload_hash`
  - `summary`
  - `error_message`
  - timestamps
- Add indexes for `report_date`, `report_type`, and `status`.
- Add helper methods or manager functions for delivery guard checks.

**Acceptance Criteria**:

- Migration exists and applies.
- A sent preview for a date prevents duplicate sent preview deliveries.
- Failed/skipped attempts do not block a later successful send.

### TICKET-I03 - Implement Telegram client

**Type**: implementation

**Goal**:
Send dry, professional Telegram messages to the configured chat.

**Implementation**:

- Add `TelegramClient` using `requests`.
- Support plain text or Telegram HTML parse mode.
- Return Telegram message IDs.
- Add timeout and useful error messages.
- Add `telegram_test` management command.

**Acceptance Criteria**:

- Client can be unit-tested with mocked HTTP.
- `telegram_test --dry-run` renders the intended message without HTTP.
- Hard Telegram API failures are surfaced to command exit status.

### TICKET-I04 - Implement report calculations

**Type**: implementation

**Goal**:
Centralize calculations for confidence, edge, best entry, and simulated P/L.

**Implementation**:

- Add calculation functions in `apps.notifications`.
- Determine predicted winner probability and matching Winner odd.
- Calculate:
  - implied probability
  - edge
  - high confidence flag
  - value bet flag
  - best entry flag
  - simulated profit/loss for R$10 stake

**Acceptance Criteria**:

- Unit tests cover both players as predicted winner.
- Missing odds produce `edge=None` and no realized P/L.
- Incorrect predictions produce `-10`.
- Correct predictions produce `(odd - 1) * 10`.

### TICKET-I05 - Implement message chunking and formatting

**Type**: implementation

**Goal**:
Render Telegram-safe report messages without splitting match details.

**Implementation**:

- Build messages from logical blocks.
- Use dry/professional headings.
- Add chunking below Telegram message size limit.
- Avoid emojis.

**Acceptance Criteria**:

- Long reports split into multiple messages.
- A match block is not split across chunks.
- Formatting is readable in plain text/HTML.

### TICKET-I06 - Build morning preview report

**Type**: implementation

**Goal**:
Generate preview data and text for all ATP matches with predictions.

**Implementation**:

- Query matches for local report date.
- Include only matches with `MLPrediction`.
- Sort by scheduled local time.
- Add final `Melhores entradas` section.
- Include data quality counts for matches without prediction or missing Winner odds.

**Acceptance Criteria**:

- All predicted ATP matches for the date appear.
- Best entries section includes high-confidence and value-bet matches.
- Empty best entries section is explicit.
- Missing predictions are counted but not rendered as predicted games.

### TICKET-I07 - Build evening closing report

**Type**: implementation

**Goal**:
Generate closing data and text for Winner market results.

**Implementation**:

- Refresh results before building the report.
- Include completed, pending, cancelled, and missing-odd counts.
- Calculate:
  - general ML accuracy
  - best entry accuracy
  - general simulated P/L
  - best entry simulated P/L
- Add pending section.

**Acceptance Criteria**:

- Pending matches appear in the closing.
- Pending and missing-odd matches do not affect realized P/L.
- Completed matches update correctness through `Match.set_result()`.

### TICKET-I08 - Implement `send_daily_preview` command

**Type**: implementation

**Goal**:
Orchestrate morning import, prediction, report building, and Telegram delivery.

**Implementation**:

- Add args:
  - `--date`
  - `--attempt`
  - `--final-attempt`
  - `--dry-run`
- Use delivery guard.
- Run today's import when report date is today.
- Ensure predictions for date.
- Skip early attempts when no predicted matches exist.
- On final attempt, send a no-data/failure message if still empty.

**Acceptance Criteria**:

- Running command twice for same date sends once.
- Early empty attempts are recorded as skipped.
- Final empty attempt sends exactly one operational message.
- Dry run prints/render payload without sending.

### TICKET-I09 - Implement `send_daily_closing` command

**Type**: implementation

**Goal**:
Orchestrate result refresh, closing report building, and Telegram delivery.

**Implementation**:

- Add args:
  - `--date`
  - `--dry-run`
- Use delivery guard.
- Refresh results using OddsAPI.
- Build closing report.
- Send Telegram chunks.

**Acceptance Criteria**:

- Running command twice for same date sends once.
- Closing includes pending matches.
- Delivery row records message IDs and summary.

### TICKET-I10 - Implement `reconcile_daily_results` command

**Type**: implementation

**Goal**:
Update late results silently after the daily closing.

**Implementation**:

- Default date should be local yesterday when run at 01:00 BRT.
- Refresh completed results using OddsAPI.
- Do not send Telegram.
- Record summary for audit.

**Acceptance Criteria**:

- Late completed matches are updated.
- No Telegram API call occurs.
- Command can run repeatedly without corrupting results.

### TICKET-I11 - Update Render cron configuration

**Type**: implementation

**Goal**:
Schedule the pipeline in Render.

**Implementation**:

- Add cron services:
  - Preview retry 1: `0 8 * * *`
  - Preview retry 2: `30 8 * * *`
  - Preview final retry: `0 9 * * *`
  - Closing: `30 23 * * *`
  - Silent reconciliation: `0 4 * * *`
- Add env vars for Telegram and thresholds.
- Add comments in docs explaining BRT to UTC conversion.

**Acceptance Criteria**:

- `render.yaml` has all required cron jobs.
- Cron commands include correct attempt/final-attempt flags.
- Telegram secrets are marked `sync: false`.

### TICKET-I12 - Add end-to-end command tests with mocks

**Type**: implementation

**Goal**:
Protect the pipeline from regressions.

**Implementation**:

- Mock OddsAPI service.
- Mock Telegram client.
- Use Django test database.
- Test preview retry behavior.
- Test closing behavior with completed and pending matches.
- Test duplicate-send protection.

**Acceptance Criteria**:

- Tests fail if Telegram sends duplicate preview/closing messages.
- Tests fail if pending matches are counted as realized P/L.
- Tests fail if best-entry calculations regress.

## Future Tickets

### TICKET-F01 - Player data enrichment pipeline

**Type**: future

**Goal**:
Improve model input quality by updating ranking, ELO, age, height, and recent stats automatically.

**Reason Deferred**:
The daily Telegram pipeline can operate with the current predictor, but prediction quality remains limited by player feature freshness.

### TICKET-F02 - User-facing notification subscriptions

**Type**: future

**Goal**:
Allow registered users to subscribe to reports or selected tournaments.

**Reason Deferred**:
The agreed MVP is a single operational Telegram recipient.

### TICKET-F03 - Support non-Winner markets

**Type**: future

**Goal**:
Evaluate and report 1st set, 2nd set, and total games markets.

**Reason Deferred**:
The current ML model predicts only the match winner.
