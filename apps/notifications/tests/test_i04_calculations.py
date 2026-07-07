import datetime

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.matches.models import Match
from apps.notifications.calculations import calculate_prediction_metrics
from apps.players.models import Player
from apps.predictions.models import MLPrediction


@override_settings(
    HIGH_CONFIDENCE_THRESHOLD=0.65,
    VALUE_BET_EDGE_THRESHOLD=0.05,
    SIMULATION_STAKE=10,
)
class ReportCalculationTests(TestCase):
    def test_calculates_probability_edge_and_best_entry_for_player_one_prediction(self):
        player_1 = Player.objects.create(name="Player One")
        player_2 = Player.objects.create(name="Player Two")
        match = Match.objects.create(
            player_1=player_1,
            player_2=player_2,
            tournament_name="ATP Test",
            round_name="R1",
            scheduled_date=timezone.make_aware(datetime.datetime(2026, 7, 7, 12, 0)),
            odds_player_1=2.50,
            odds_player_2=1.60,
        )
        prediction = MLPrediction.objects.create(
            match=match,
            predicted_winner=player_1,
            probability_player_1=0.70,
            probability_player_2=0.30,
        )

        metrics = calculate_prediction_metrics(match, prediction)

        self.assertEqual(metrics.predicted_winner, player_1)
        self.assertEqual(metrics.model_probability, 0.70)
        self.assertEqual(metrics.winner_odd, 2.50)
        self.assertAlmostEqual(metrics.implied_probability, 0.40)
        self.assertAlmostEqual(metrics.edge, 0.30)
        self.assertTrue(metrics.is_high_confidence)
        self.assertTrue(metrics.is_value_bet)
        self.assertTrue(metrics.is_best_entry)

    def test_calculates_player_two_probability_and_profit_for_correct_prediction(self):
        player_1 = Player.objects.create(name="Player One")
        player_2 = Player.objects.create(name="Player Two")
        match = Match.objects.create(
            player_1=player_1,
            player_2=player_2,
            tournament_name="ATP Test",
            round_name="R1",
            scheduled_date=timezone.make_aware(datetime.datetime(2026, 7, 7, 12, 0)),
            odds_player_1=1.50,
            odds_player_2=2.20,
        )
        prediction = MLPrediction.objects.create(
            match=match,
            predicted_winner=player_2,
            probability_player_1=0.35,
            probability_player_2=0.65,
        )
        match.set_result(player_2, "2-0")

        metrics = calculate_prediction_metrics(match, prediction)

        self.assertEqual(metrics.predicted_winner, player_2)
        self.assertEqual(metrics.model_probability, 0.65)
        self.assertEqual(metrics.winner_odd, 2.20)
        self.assertAlmostEqual(metrics.simulated_profit_loss, 12.0)

    def test_missing_odds_have_no_edge_or_realized_profit(self):
        player_1 = Player.objects.create(name="Player One")
        player_2 = Player.objects.create(name="Player Two")
        match = Match.objects.create(
            player_1=player_1,
            player_2=player_2,
            tournament_name="ATP Test",
            round_name="R1",
            scheduled_date=timezone.make_aware(datetime.datetime(2026, 7, 7, 12, 0)),
        )
        prediction = MLPrediction.objects.create(
            match=match,
            predicted_winner=player_1,
            probability_player_1=0.80,
            probability_player_2=0.20,
        )
        match.set_result(player_1, "2-0")

        metrics = calculate_prediction_metrics(match, prediction)

        self.assertIsNone(metrics.winner_odd)
        self.assertIsNone(metrics.edge)
        self.assertFalse(metrics.is_value_bet)
        self.assertIsNone(metrics.simulated_profit_loss)

    def test_incorrect_completed_prediction_loses_the_stake(self):
        player_1 = Player.objects.create(name="Player One")
        player_2 = Player.objects.create(name="Player Two")
        match = Match.objects.create(
            player_1=player_1,
            player_2=player_2,
            tournament_name="ATP Test",
            round_name="R1",
            scheduled_date=timezone.make_aware(datetime.datetime(2026, 7, 7, 12, 0)),
            odds_player_1=1.90,
            odds_player_2=1.90,
        )
        prediction = MLPrediction.objects.create(
            match=match,
            predicted_winner=player_1,
            probability_player_1=0.60,
            probability_player_2=0.40,
        )
        match.set_result(player_2, "1-2")

        metrics = calculate_prediction_metrics(match, prediction)

        self.assertEqual(metrics.simulated_profit_loss, -10)
