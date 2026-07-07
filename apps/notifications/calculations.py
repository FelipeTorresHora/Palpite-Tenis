from dataclasses import dataclass

from django.conf import settings


@dataclass(frozen=True)
class PredictionMetrics:
    predicted_winner: object
    model_probability: float
    winner_odd: float | None
    implied_probability: float | None
    edge: float | None
    is_high_confidence: bool
    is_value_bet: bool
    is_best_entry: bool
    simulated_profit_loss: float | None = None


def calculate_prediction_metrics(match, prediction) -> PredictionMetrics:
    predicted_player_one = prediction.predicted_winner_id == match.player_1_id
    model_probability = (
        prediction.probability_player_1
        if predicted_player_one
        else prediction.probability_player_2
    )
    winner_odd = match.odds_player_1 if predicted_player_one else match.odds_player_2
    implied_probability = None
    edge = None
    if winner_odd:
        implied_probability = 1 / winner_odd
        edge = model_probability - implied_probability

    is_high_confidence = model_probability >= getattr(settings, "HIGH_CONFIDENCE_THRESHOLD", 0.65)
    is_value_bet = edge is not None and edge >= getattr(settings, "VALUE_BET_EDGE_THRESHOLD", 0.05)
    simulated_profit_loss = None
    if winner_odd and match.status == match.Status.COMPLETED and match.winner_id:
        stake = getattr(settings, "SIMULATION_STAKE", 10)
        if match.winner_id == prediction.predicted_winner_id:
            simulated_profit_loss = (winner_odd - 1) * stake
        else:
            simulated_profit_loss = -stake

    return PredictionMetrics(
        predicted_winner=prediction.predicted_winner,
        model_probability=model_probability,
        winner_odd=winner_odd,
        implied_probability=implied_probability,
        edge=edge,
        is_high_confidence=is_high_confidence,
        is_value_bet=is_value_bet,
        is_best_entry=is_high_confidence or is_value_bet,
        simulated_profit_loss=simulated_profit_loss,
    )
