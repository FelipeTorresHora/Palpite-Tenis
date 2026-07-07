import datetime
from unittest.mock import patch

from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.matches.models import Match
from apps.notifications.models import DailyReportDelivery
from apps.players.models import Player
from apps.predictions.models import MLPrediction


@override_settings(TELEGRAM_BOT_TOKEN="token-123", TELEGRAM_CHAT_ID="chat-456")
class SendDailyClosingCommandTests(TestCase):
    def test_closing_refreshes_results_sends_once_and_records_summary(self):
        report_date = datetime.date(2026, 7, 7)
        player_1 = Player.objects.create(name="Pending")
        player_2 = Player.objects.create(name="Opponent")
        match = Match.objects.create(
            player_1=player_1,
            player_2=player_2,
            tournament_name="ATP Test",
            round_name="R1",
            scheduled_date=timezone.make_aware(datetime.datetime(2026, 7, 7, 20, 0)),
            odds_player_1=1.70,
            odds_player_2=2.10,
        )
        MLPrediction.objects.create(
            match=match,
            predicted_winner=player_1,
            probability_player_1=0.70,
            probability_player_2=0.30,
        )

        with (
            patch("apps.notifications.management.commands.send_daily_closing.refresh_results_for_date") as refresh,
            patch("apps.notifications.management.commands.send_daily_closing.TelegramClient") as telegram_client,
        ):
            telegram_client.return_value.send_message.return_value = 201

            call_command("send_daily_closing", "--date", report_date.isoformat())
            call_command("send_daily_closing", "--date", report_date.isoformat())

        refresh.assert_called_once_with(report_date)
        self.assertEqual(telegram_client.return_value.send_message.call_count, 1)
        sent = DailyReportDelivery.objects.get(
            report_date=report_date,
            report_type=DailyReportDelivery.ReportType.CLOSING,
            status=DailyReportDelivery.Status.SENT,
        )
        self.assertEqual(sent.telegram_message_ids, [201])
        self.assertEqual(sent.summary["pending"], 1)
