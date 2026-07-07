import datetime
from dataclasses import dataclass

from django.utils import timezone

from apps.matches.models import Match
from apps.notifications.calculations import calculate_prediction_metrics
from apps.notifications.formatting import MessageBlock, build_message_chunks


@dataclass(frozen=True)
class ReportPayload:
    chunks: list[str]
    summary: dict

    @property
    def text(self):
        return "\n\n".join(self.chunks)


def build_preview_report(report_date):
    matches = _matches_for_local_date(report_date)
    predicted = []
    without_prediction = 0
    missing_winner_odds = 0
    best_entries = []
    blocks = []

    for match in matches:
        prediction = _get_prediction(match)
        if prediction is None:
            without_prediction += 1
            continue

        metrics = calculate_prediction_metrics(match, prediction)
        predicted.append(match)
        if metrics.winner_odd is None:
            missing_winner_odds += 1
        if metrics.is_best_entry:
            best_entries.append((match, metrics))
        blocks.append(_preview_match_block(match, metrics))

    blocks.append(_best_entries_block(best_entries))
    summary = {
        "report_type": "preview",
        "report_date": report_date.isoformat(),
        "predicted_matches": len(predicted),
        "matches_without_prediction": without_prediction,
        "missing_winner_odds": missing_winner_odds,
        "best_entries": len(best_entries),
    }
    chunks = build_message_chunks(
        title=f"Previa diaria - {report_date:%d/%m/%Y}",
        summary_lines=[
            f"Jogos com previsao: {len(predicted)}",
            f"Sem previsao: {without_prediction}",
            f"Sem odds Winner: {missing_winner_odds}",
        ],
        blocks=blocks,
    )
    return ReportPayload(chunks=chunks, summary=summary)


def build_closing_report(report_date):
    matches = _matches_for_local_date(report_date)
    completed = []
    pending = []
    cancelled = []
    missing_winner_odds = 0
    correct_count = 0
    general_profit_loss = 0.0
    best_entry_profit_loss = 0.0
    blocks = []

    for match in matches:
        prediction = _get_prediction(match)
        if prediction is None:
            continue

        metrics = calculate_prediction_metrics(match, prediction)
        if metrics.winner_odd is None and match.status != Match.Status.CANCELLED:
            missing_winner_odds += 1

        if match.status == Match.Status.COMPLETED:
            completed.append((match, metrics))
            if match.winner_id == prediction.predicted_winner_id:
                correct_count += 1
            if metrics.simulated_profit_loss is not None:
                general_profit_loss += metrics.simulated_profit_loss
                if metrics.is_best_entry:
                    best_entry_profit_loss += metrics.simulated_profit_loss
            blocks.append(_closing_completed_block(match, metrics))
        elif match.status == Match.Status.CANCELLED:
            cancelled.append((match, metrics))
        else:
            pending.append((match, metrics))

    accuracy = (correct_count / len(completed)) if completed else None
    blocks.append(_pending_matches_block(pending))
    summary = {
        "report_type": "closing",
        "report_date": report_date.isoformat(),
        "completed": len(completed),
        "pending": len(pending),
        "cancelled": len(cancelled),
        "missing_winner_odds": missing_winner_odds,
        "general_accuracy": accuracy,
        "best_entry_accuracy": _best_entry_accuracy(completed),
        "general_profit_loss": general_profit_loss,
        "best_entry_profit_loss": best_entry_profit_loss,
    }
    chunks = build_message_chunks(
        title=f"Fechamento diario - {report_date:%d/%m/%Y}",
        summary_lines=[
            f"Finalizadas: {len(completed)}",
            f"Pendentes: {len(pending)}",
            f"Canceladas: {len(cancelled)}",
            f"Sem odds Winner: {missing_winner_odds}",
            f"Acuracia geral: {_format_percent_or_dash(accuracy)}",
            f"Resultado geral ML: R$ {general_profit_loss:.2f}",
            f"Resultado melhores entradas: R$ {best_entry_profit_loss:.2f}",
        ],
        blocks=blocks,
    )
    return ReportPayload(chunks=chunks, summary=summary)


def _matches_for_local_date(report_date):
    current_timezone = timezone.get_current_timezone()
    start = timezone.make_aware(
        datetime.datetime.combine(report_date, datetime.time.min),
        current_timezone,
    )
    end = start + datetime.timedelta(days=1)
    return list(
        Match.objects.filter(scheduled_date__gte=start, scheduled_date__lt=end)
        .select_related("player_1", "player_2", "ml_prediction", "ml_prediction__predicted_winner")
        .order_by("scheduled_date", "id")
    )


def _get_prediction(match):
    try:
        return match.ml_prediction
    except Match.ml_prediction.RelatedObjectDoesNotExist:
        return None


def _preview_match_block(match, metrics):
    local_time = timezone.localtime(match.scheduled_date).strftime("%H:%M")
    tags = _metric_tags(metrics)
    lines = [
        f"{match.player_1.name} vs {match.player_2.name}",
        f"Previsao: {metrics.predicted_winner.name} ({metrics.model_probability:.1%})",
    ]
    if metrics.winner_odd is not None:
        lines.append(f"Odd Winner: {metrics.winner_odd:.2f}")
    else:
        lines.append("Odd Winner: indisponivel")
    if metrics.edge is not None:
        lines.append(f"Edge: {metrics.edge:.1%}")
    if tags:
        lines.append(f"Tags: {', '.join(tags)}")

    return MessageBlock(
        title=f"{local_time} - {match.tournament_name}, {match.round_name}",
        lines=lines,
    )


def _closing_completed_block(match, metrics):
    local_time = timezone.localtime(match.scheduled_date).strftime("%H:%M")
    result = "acerto" if match.winner_id == metrics.predicted_winner.id else "erro"
    pl = "n/a" if metrics.simulated_profit_loss is None else f"R$ {metrics.simulated_profit_loss:.2f}"
    odd = "indisponivel" if metrics.winner_odd is None else f"{metrics.winner_odd:.2f}"
    return MessageBlock(
        title=f"{local_time} - {match.tournament_name}, {match.round_name}",
        lines=[
            f"{match.player_1.name} vs {match.player_2.name}",
            f"Previsao: {metrics.predicted_winner.name} ({metrics.model_probability:.1%})",
            f"Odd Winner: {odd}",
            f"Resultado: {match.winner.name} {match.score}".strip(),
            f"Status ML: {result}",
            f"P/L simulado: {pl}",
        ],
    )


def _pending_matches_block(pending_matches):
    if not pending_matches:
        return MessageBlock("Partidas pendentes", ["Nenhuma partida pendente."])

    lines = []
    for match, metrics in pending_matches:
        local_time = timezone.localtime(match.scheduled_date).strftime("%H:%M")
        lines.append(
            f"- {local_time} {match.player_1.name} vs {match.player_2.name}: "
            f"previsao {metrics.predicted_winner.name}"
        )
    return MessageBlock("Partidas pendentes", lines)


def _best_entries_block(best_entries):
    if not best_entries:
        return MessageBlock("Melhores entradas", ["Nenhuma melhor entrada encontrada."])

    lines = []
    for match, metrics in best_entries:
        local_time = timezone.localtime(match.scheduled_date).strftime("%H:%M")
        tags = ", ".join(_metric_tags(metrics))
        lines.append(
            f"- {local_time} {match.player_1.name} vs {match.player_2.name}: "
            f"{metrics.predicted_winner.name} ({tags})"
        )
    return MessageBlock("Melhores entradas", lines)


def _metric_tags(metrics):
    tags = []
    if metrics.is_high_confidence:
        tags.append("Alta confianca")
    if metrics.is_value_bet:
        tags.append("Value bet")
    return tags


def _best_entry_accuracy(completed):
    best_entries = [(match, metrics) for match, metrics in completed if metrics.is_best_entry]
    if not best_entries:
        return None
    correct = sum(1 for match, metrics in best_entries if match.winner_id == metrics.predicted_winner.id)
    return correct / len(best_entries)


def _format_percent_or_dash(value):
    if value is None:
        return "-"
    return f"{value:.1%}"
