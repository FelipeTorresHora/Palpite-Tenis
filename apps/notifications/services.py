import datetime
import logging

from django.utils import timezone

from apps.matches.models import Match

logger = logging.getLogger(__name__)


def ensure_predictions_for_date(report_date):
    start, end = local_day_range(report_date)
    matches = (
        Match.objects.filter(
            scheduled_date__gte=start,
            scheduled_date__lt=end,
            status=Match.Status.SCHEDULED,
        )
        .select_related("player_1", "player_2")
        .order_by("scheduled_date", "id")
    )

    created = 0
    for match in matches:
        if _has_ml_prediction(match):
            continue
        _ensure_player_defaults(match.player_1)
        _ensure_player_defaults(match.player_2)
        try:
            from ml.predictor import make_prediction

            make_prediction(match)
            created += 1
        except Exception:
            logger.exception("Falha ao gerar predição para match_id=%s", match.id)
    return created


def refresh_results_for_date(report_date):
    from apps.matches.services import OddsAPIService

    return OddsAPIService().import_results_for_date(report_date)


def local_day_range(report_date):
    current_timezone = timezone.get_current_timezone()
    start = timezone.make_aware(
        datetime.datetime.combine(report_date, datetime.time.min),
        current_timezone,
    )
    return start, start + datetime.timedelta(days=1)


def _has_ml_prediction(match):
    try:
        match.ml_prediction
        return True
    except Match.ml_prediction.RelatedObjectDoesNotExist:
        return False


def _ensure_player_defaults(player):
    updates = []
    defaults = {
        "age": 25,
        "height_cm": 180,
        "current_atp_rank": 100,
        "current_elo": 1500,
    }
    for field, value in defaults.items():
        if getattr(player, field) is None:
            setattr(player, field, value)
            updates.append(field)
    if updates:
        player.save(update_fields=updates)
