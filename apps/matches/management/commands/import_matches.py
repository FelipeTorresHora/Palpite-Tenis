from django.core.management.base import BaseCommand
from apps.matches.services import OddsAPIService


class Command(BaseCommand):
    help = 'Importa as partidas ATP de tênis do dia via OddsAPI e atualiza resultados finalizados'

    def handle(self, *args, **options):
        self.stdout.write("Iniciando importação das partidas de hoje via OddsAPI...")

        service = OddsAPIService()
        try:
            imported, updated = service.import_today_matches()
            self.stdout.write(
                self.style.SUCCESS(
                    f"Concluído! {imported} partidas importadas, {updated} resultados atualizados."
                )
            )
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"Erro ao importar partidas: {e}"))
