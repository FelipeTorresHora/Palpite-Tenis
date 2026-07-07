from django.core.management.base import BaseCommand
from apps.matches.models import Match


class Command(BaseCommand):
    help = 'Remove partidas do banco (por padrão, todas; --legacy remove só as sem fixture_id)'

    def add_arguments(self, parser):
        parser.add_argument(
            '--legacy',
            action='store_true',
            help='Remove apenas partidas sem fixture_id (importadas pela API antiga)',
        )

    def handle(self, *args, **options):
        qs = Match.objects.filter(fixture_id__isnull=True) if options['legacy'] else Match.objects.all()
        total = qs.count()
        label = 'legacy (sem fixture_id)' if options['legacy'] else 'total'
        qs.delete()
        self.stdout.write(self.style.SUCCESS(f"Partidas removidas [{label}]: {total}"))
