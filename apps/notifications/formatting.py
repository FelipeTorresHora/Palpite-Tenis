from dataclasses import dataclass


TELEGRAM_MESSAGE_LIMIT = 3900


@dataclass(frozen=True)
class MessageBlock:
    title: str
    lines: list[str]

    def render(self) -> str:
        body = "\n".join(line for line in self.lines if line)
        return f"{self.title}\n{body}" if body else self.title


def build_message_chunks(title, summary_lines=None, blocks=None, limit=TELEGRAM_MESSAGE_LIMIT):
    summary_lines = summary_lines or []
    blocks = blocks or []
    prefix = "\n".join([title, *summary_lines]).strip()
    chunks = []
    current = prefix

    for block in blocks:
        rendered = block.render()
        if len(rendered) > limit:
            raise ValueError(f"Message block exceeds Telegram limit: {block.title}")

        separator = "\n\n" if current else ""
        candidate = f"{current}{separator}{rendered}" if current else rendered
        if len(candidate) <= limit:
            current = candidate
            continue

        if current:
            chunks.append(current)
        current = rendered

    if current:
        chunks.append(current)

    return chunks
