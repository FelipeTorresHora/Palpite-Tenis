import datetime

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.matches.models import Match
from apps.notifications.reports import build_preview_report
from apps.players.models import Player
from apps.predictions.models import MLPrediction


@override_settings(
    HIGH_CONFIDENCE_THRESHOLD=0.65,
    VALUE_BET_EDGE_THRESHOLD=0.05,
    SIMULATION_STAKE=10,
)
class PreviewReportTests(TestCase):
    def _player(self, name):
        return Player.objects.create(name=name)

    def _match(self, player_1, player_2, hour, **kwargs):
        return Match.objects.create(
            player_1=player_1,
            player_2=player_2,
            tournament_name=kwargs.pop("tournament_name", "ATP Test"),
            round_name=kwargs.pop("round_name", "R1"),
            scheduled_date=timezone.make_aware(datetime.datetime(2026, 7, 7, hour, 0)),
            **kwargs,
        )

    def test_preview_renders_predicted_matches_and_counts_data_quality_gaps(self):
        p1 = self._player("Alpha")
        p2 = self._player("Beta")
        p3 = self._player("Gamma")
        p4 = self._player("Delta")
        p5 = self._player("No Prediction")
        p6 = self._player("Opponent")

        first_match = self._match(p1, p2, 8, odds_player_1=2.50, odds_player_2=1.60)
        second_match = self._match(p3, p4, 10)
        self._match(p5, p6, 9, odds_player_1=1.90, odds_player_2=1.90)
        MLPrediction.objects.create(
            match=first_match,
            predicted_winner=p1,
            probability_player_1=0.70,
            probability_player_2=0.30,
        )
        MLPrediction.objects.create(
            match=second_match,
            predicted_winner=p4,
            probability_player_1=0.40,
            probability_player_2=0.60,
        )

        report = build_preview_report(datetime.date(2026, 7, 7))
        text = "\n".join(report.chunks)

        self.assertEqual(report.summary["predicted_matches"], 2)
        self.assertEqual(report.summary["matches_without_prediction"], 1)
        self.assertEqual(report.summary["missing_winner_odds"], 1)
        self.assertIn("Alpha vs Beta", text)
        self.assertIn("Gamma vs Delta", text)
        self.assertNotIn("No Prediction vs Opponent", text)
        self.assertLess(text.index("08:00"), text.index("10:00"))

    def test_preview_best_entries_section_lists_qualified_matches(self):
        p1 = self._player("Value Player")
        p2 = self._player("Market Player")
        match = self._match(p1, p2, 8, odds_player_1=2.50, odds_player_2=1.60)
        MLPrediction.objects.create(
            match=match,
            predicted_winner=p1,
            probability_player_1=0.70,
            probability_player_2=0.30,
        )

        report = build_preview_report(datetime.date(2026, 7, 7))
        text = "\n".join(report.chunks)

        self.assertIn("Melhores entradas", text)
        self.assertIn("Value Player vs Market Player", text)
        self.assertIn("Alta confianca", text)
        self.assertIn("Value bet", text)

    def test_preview_empty_best_entries_section_is_explicit(self):
        p1 = self._player("Modest Player")
        p2 = self._player("Opponent")
        match = self._match(p1, p2, 8, odds_player_1=1.50, odds_player_2=2.80)
        MLPrediction.objects.create(
            match=match,
            predicted_winner=p1,
            probability_player_1=0.55,
            probability_player_2=0.45,
        )

        report = build_preview_report(datetime.date(2026, 7, 7))

        self.assertIn("Nenhuma melhor entrada encontrada.", "\n".join(report.chunks))
