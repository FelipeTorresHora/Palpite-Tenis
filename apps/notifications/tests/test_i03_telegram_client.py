from unittest.mock import Mock
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.test import SimpleTestCase
from django.test import override_settings

from apps.notifications.telegram import TelegramClient, TelegramDeliveryError


class TelegramClientTests(SimpleTestCase):
    def test_send_message_returns_telegram_message_id(self):
        response = Mock()
        response.json.return_value = {"ok": True, "result": {"message_id": 456}}
        response.raise_for_status.return_value = None
        session = Mock()
        session.post.return_value = response

        client = TelegramClient(
            bot_token="token-123",
            chat_id="chat-456",
            session=session,
            timeout=7,
        )

        message_id = client.send_message("Previa diaria")

        self.assertEqual(message_id, 456)
        session.post.assert_called_once_with(
            "https://api.telegram.org/bottoken-123/sendMessage",
            json={
                "chat_id": "chat-456",
                "text": "Previa diaria",
                "disable_web_page_preview": True,
                "parse_mode": "HTML",
            },
            timeout=7,
        )

    def test_send_message_raises_clear_error_when_telegram_rejects_payload(self):
        response = Mock()
        response.json.return_value = {"ok": False, "description": "Bad Request: chat not found"}
        response.raise_for_status.return_value = None
        session = Mock()
        session.post.return_value = response

        client = TelegramClient(bot_token="token-123", chat_id="chat-456", session=session)

        with self.assertRaisesMessage(TelegramDeliveryError, "Bad Request: chat not found"):
            client.send_message("Teste operacional")


class TelegramTestCommandTests(SimpleTestCase):
    @override_settings(TELEGRAM_BOT_TOKEN="token-123", TELEGRAM_CHAT_ID="chat-456")
    @patch("apps.notifications.telegram.TelegramClient.send_message")
    def test_dry_run_prints_payload_without_sending_http(self, send_message):
        out = StringIO()

        call_command("telegram_test", "--dry-run", stdout=out)

        send_message.assert_not_called()
        self.assertIn("Teste operacional Telegram", out.getvalue())
        self.assertIn("chat-456", out.getvalue())
