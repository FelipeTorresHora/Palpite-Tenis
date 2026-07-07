from django.test import SimpleTestCase

from apps.notifications.formatting import MessageBlock, build_message_chunks


class MessageFormattingTests(SimpleTestCase):
    def test_long_reports_split_without_splitting_match_blocks(self):
        blocks = [
            MessageBlock("Match 1", ["Player A vs Player B", "Previsao: Player A"]),
            MessageBlock("Match 2", ["Player C vs Player D", "Previsao: Player C"]),
            MessageBlock("Match 3", ["Player E vs Player F", "Previsao: Player E"]),
        ]

        chunks = build_message_chunks(
            title="Previa diaria - 2026-07-07",
            summary_lines=["Jogos com previsao: 3"],
            blocks=blocks,
            limit=120,
        )

        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(len(chunk) <= 120 for chunk in chunks))
        for block in blocks:
            rendered_block = block.render()
            self.assertTrue(any(rendered_block in chunk for chunk in chunks))
