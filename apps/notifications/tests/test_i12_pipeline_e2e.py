import datetime
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.matches.models import Match
from apps.notifications.models import DailyReportDelivery
from apps.players.models import Player
from apps.predictions.models import MLPrediction


@override_settings(
    TELEGRAM_BOT_TOKEN="token-123",
    TELEGRAM_CHAT_ID="chat-456",
    HIGH_CONFIDENCE_THRESHOLD=0.65,
    VALUE_BET_EDGE_THRESHOLD=0.05,
    SIMULATION_STAKE=10,
)
class DailyTelegramPipelineE2ETests(TestCase):
    def _player(self, name):
        return Player.objects.create(name=name)

    def _match(self, player_1, player_2, hour, **kwargs):
        return Match.objects.create(
            player_1=player_1,
            player_2=player_2,
            tournament_name="ATP Test",
            round_name="R1",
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

    def test_preview_command_does_not_send_duplicate_predicted_report(self):
        report_date = datetime.date(2026, 7, 7)
        player_1 = self._player("Preview Pick")
        player_2 = self._player("Preview Opponent")
        match = self._match(player_1, player_2, 8, odds_player_1=2.50, odds_player_2=1.60)
        self._prediction(match, player_1)

        with (
            patch("apps.notifications.management.commands.send_daily_preview.OddsAPIService") as odds_service,
            patch("apps.notifications.management.commands.send_daily_preview.ensure_predictions_for_date") as ensure_predictions,
            patch("apps.notifications.management.commands.send_daily_preview.TelegramClient") as telegram_client,
        ):
            telegram_client.return_value.send_message.return_value = 301

            call_command("send_daily_preview", "--date", report_date.isoformat())
            call_command("send_daily_preview", "--date", report_date.isoformat())

        odds_service.return_value.import_today_matches.assert_called_once()
        ensure_predictions.assert_called_once_with(report_date)
        self.assertEqual(telegram_client.return_value.send_message.call_count, 1)
        sent = DailyReportDelivery.objects.get(
            report_date=report_date,
            report_type=DailyReportDelivery.ReportType.PREVIEW,
            status=DailyReportDelivery.Status.SENT,
        )
        self.assertEqual(sent.summary["predicted_matches"], 1)
        self.assertEqual(sent.telegram_message_ids, [301])

    def test_closing_command_excludes_pending_matches_from_best_entry_profit(self):
        report_date = datetime.date(2026, 7, 7)
        completed_pick = self._player("Completed Pick")
        completed_opponent = self._player("Completed Opponent")
        completed = self._match(
            completed_pick,
            completed_opponent,
            8,
            odds_player_1=2.00,
            odds_player_2=1.80,
        )
        self._prediction(completed, completed_pick, p1=0.70, p2=0.30)
        completed.set_result(completed_pick, "2-0")

        pending_pick = self._player("Pending Pick")
        pending_opponent = self._player("Pending Opponent")
        pending = self._match(
            pending_pick,
            pending_opponent,
            10,
            odds_player_1=2.20,
            odds_player_2=1.70,
        )
        self._prediction(pending, pending_pick, p1=0.75, p2=0.25)

        with (
            patch("apps.notifications.management.commands.send_daily_closing.refresh_results_for_date") as refresh,
            patch("apps.notifications.management.commands.send_daily_closing.TelegramClient") as telegram_client,
        ):
            telegram_client.return_value.send_message.return_value = 401

            call_command("send_daily_closing", "--date", report_date.isoformat())
            call_command("send_daily_closing", "--date", report_date.isoformat())

        refresh.assert_called_once_with(report_date)
        self.assertEqual(telegram_client.return_value.send_message.call_count, 1)
        sent = DailyReportDelivery.objects.get(
            report_date=report_date,
            report_type=DailyReportDelivery.ReportType.CLOSING,
            status=DailyReportDelivery.Status.SENT,
        )
        self.assertEqual(sent.summary["pending"], 1)
        self.assertAlmostEqual(sent.summary["general_profit_loss"], 10.0)
        self.assertAlmostEqual(sent.summary["best_entry_profit_loss"], 10.0)
