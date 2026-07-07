import requests
from django.conf import settings


class TelegramConfigurationError(RuntimeError):
    pass


class TelegramDeliveryError(RuntimeError):
    pass


class TelegramClient:
    BASE_URL = "https://api.telegram.org"

    def __init__(self, bot_token=None, chat_id=None, parse_mode="HTML", session=None, timeout=10):
        self.bot_token = bot_token if bot_token is not None else getattr(settings, "TELEGRAM_BOT_TOKEN", "")
        self.chat_id = chat_id if chat_id is not None else getattr(settings, "TELEGRAM_CHAT_ID", "")
        self.parse_mode = parse_mode
        self.session = session or requests
        self.timeout = timeout

    def send_message(self, text):
        if not self.bot_token or not self.chat_id:
            raise TelegramConfigurationError(
                "TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID must be configured."
            )

        payload = {
            "chat_id": self.chat_id,
            "text": text,
            "disable_web_page_preview": True,
            "parse_mode": self.parse_mode,
        }
        response = self.session.post(
            f"{self.BASE_URL}/bot{self.bot_token}/sendMessage",
            json=payload,
            timeout=self.timeout,
        )
        response.raise_for_status()
        data = response.json()
        if not data.get("ok"):
            description = data.get("description") or "Telegram API rejected the message."
            raise TelegramDeliveryError(description)
        return data["result"]["message_id"]
