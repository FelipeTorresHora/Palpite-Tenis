import datetime
from django.core.management.base import BaseCommand
from apps.matches.services import OddsAPIService


class Command(BaseCommand):
    help = (
        'Importa partidas ATP finalizadas de um período via OddsAPI (/fixtures?statusId=2). '
        'Nota: a API retorna apenas partidas recentes (normalmente últimas 24h do plano gratuito).'
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--days',
            type=int,
            default=1,
            help='Quantos dias atrás buscar (default: 1)',
        )

    def handle(self, *args, **options):
        days = options['days']
        now = datetime.datetime.now(tz=datetime.timezone.utc)
        start = now - datetime.timedelta(days=days)

        self.stdout.write(
            f'Buscando partidas ATP finalizadas de {start.date()} a {now.date()}...'
        )

        service = OddsAPIService()
        try:
            imported, updated = service.import_historical_matches(
                int(start.timestamp()),
                int(now.timestamp()),
            )
            self.stdout.write(self.style.SUCCESS(
                f'Concluído: {imported} novas partidas importadas, {updated} resultados atualizados.'
            ))
        except Exception as e:
            self.stderr.write(self.style.ERROR(f'Erro: {e}'))
