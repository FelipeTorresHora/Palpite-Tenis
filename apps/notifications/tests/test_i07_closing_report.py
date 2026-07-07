import datetime

from django.test import TestCase, override_settings
from django.utils import timezone

from apps.matches.models import Match
from apps.notifications.reports import build_closing_report
from apps.players.models import Player
from apps.predictions.models import MLPrediction


@override_settings(
    HIGH_CONFIDENCE_THRESHOLD=0.65,
    VALUE_BET_EDGE_THRESHOLD=0.05,
    SIMULATION_STAKE=10,
)
class ClosingReportTests(TestCase):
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

    def _prediction(self, match, winner, p1=0.70, p2=0.30):
        return MLPrediction.objects.create(
            match=match,
            predicted_winner=winner,
            probability_player_1=p1,
            probability_player_2=p2,
        )

    def test_closing_counts_statuses_and_excludes_pending_and_missing_odds_from_pl(self):
        p1 = self._player("Correct")
        p2 = self._player("Loser")
        completed_correct = self._match(p1, p2, 8, odds_player_1=2.00, odds_player_2=1.80)
        self._prediction(completed_correct, p1)
        completed_correct.set_result(p1, "2-0")

        p3 = self._player("Wrong Pick")
        p4 = self._player("Winner")
        completed_wrong = self._match(p3, p4, 10, odds_player_1=1.90, odds_player_2=1.90)
        self._prediction(completed_wrong, p3, p1=0.55, p2=0.45)
        completed_wrong.set_result(p4, "0-2")

        p5 = self._player("Missing Odd")
        p6 = self._player("Opponent")
        missing_odd = self._match(p5, p6, 12)
        self._prediction(missing_odd, p5, p1=0.80, p2=0.20)
        missing_odd.set_result(p5, "2-1")

        p7 = self._player("Pending")
        p8 = self._player("Still Pending")
        pending = self._match(p7, p8, 14, odds_player_1=1.70, odds_player_2=2.10)
        self._prediction(pending, p7)

        p9 = self._player("Cancelled")
        p10 = self._player("No Match")
        cancelled = self._match(p9, p10, 16, status=Match.Status.CANCELLED)
        self._prediction(cancelled, p9)

        report = build_closing_report(datetime.date(2026, 7, 7))
        text = "\n".join(report.chunks)

        self.assertEqual(report.summary["completed"], 3)
        self.assertEqual(report.summary["pending"], 1)
        self.assertEqual(report.summary["cancelled"], 1)
        self.assertEqual(report.summary["missing_winner_odds"], 1)
        self.assertAlmostEqual(report.summary["general_profit_loss"], 0.0)
        self.assertAlmostEqual(report.summary["best_entry_profit_loss"], 10.0)
        self.assertIn("Partidas pendentes", text)
        self.assertIn("Pending vs Still Pending", text)
        self.assertIn("Acuracia geral: 66.7%", text)
