import datetime
import io

from django.core.management import call_command
from django.test import SimpleTestCase
from unittest.mock import patch


class UpdateResultsCommandTests(SimpleTestCase):
    def test_update_results_uses_oddsapi_date_refresh_without_flashscore(self):
        out = io.StringIO()
        report_date = datetime.date(2026, 7, 7)

        with patch(
            "apps.matches.management.commands.update_results.OddsAPIService"
        ) as service_class:
            service_class.return_value.import_results_for_date.return_value = (1, 2)

            call_command("update_results", "--date", report_date.isoformat(), stdout=out)

        service_class.return_value.import_results_for_date.assert_called_once_with(report_date)
        self.assertIn("importadas=1", out.getvalue())
        self.assertIn("atualizadas=2", out.getvalue())

    def test_update_results_help_documents_free_plan_limitation(self):
        from apps.matches.management.commands.update_results import Command

        self.assertIn("plano gratuito", Command.help)
