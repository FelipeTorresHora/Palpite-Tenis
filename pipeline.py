import os
import django


def _setup_django() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
    django.setup()


def main() -> int:
    _setup_django()

    from django.conf import settings
    from apps.matches.services import OddsAPIService

    if not settings.ODDSAPI_KEY:
        print("ERRO: ODDSAPI_KEY nao configurada no .env.")
        return 1

    print("Buscando partidas ATP de hoje via OddsAPI...")

    service = OddsAPIService()
    try:
        imported, updated = service.import_today_matches()
        print(f"TOTAL: {imported} partidas importadas, {updated} resultados atualizados.")
    except Exception as exc:
        print(f"ERRO: {exc}")
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
