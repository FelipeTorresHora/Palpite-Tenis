from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.notifications.telegram import (
    TelegramClient,
    TelegramConfigurationError,
    TelegramDeliveryError,
)


class Command(BaseCommand):
    help = "Envia uma mensagem operacional de teste para o Telegram."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true", help="Renderiza sem enviar ao Telegram.")

    def handle(self, *args, **options):
        message = "Teste operacional Telegram - Palpite-Tenis"
        chat_id = getattr(settings, "TELEGRAM_CHAT_ID", "")

        if options["dry_run"]:
            self.stdout.write(f"Dry run Telegram para chat {chat_id or '(nao configurado)'}:")
            self.stdout.write(message)
            return

        try:
            message_id = TelegramClient().send_message(message)
        except (TelegramConfigurationError, TelegramDeliveryError) as exc:
            raise CommandError(str(exc)) from exc

        self.stdout.write(self.style.SUCCESS(f"Mensagem enviada: {message_id}"))
