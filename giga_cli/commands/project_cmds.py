"""Команды проектного слоя: шаблоны промптов из .giga/prompts/*.md."""
from __future__ import annotations

from .base import Command, CommandResult
from ..project import PromptTemplates


class PromptCommand(Command):
    """/prompt — список шаблонов; /prompt <имя> [доп. текст] — отправить шаблон агенту."""

    name = "/prompt"
    aliases = ("/prompts",)

    def execute(self, app, history, args):
        templates = PromptTemplates(app.workdir)
        names = templates.names()
        ui = app.ui
        if not args.strip():
            if not names:
                ui.print("📭 шаблонов нет: создай .giga/prompts/<имя>.md")
                return CommandResult()
            ui.print("Шаблоны промптов (.giga/prompts): " + ", ".join(names))
            ui.print("использование: /prompt <имя> [доп. текст]")
            return CommandResult()

        parts = args.strip().split(None, 1)
        name = parts[0]
        extra = parts[1].strip() if len(parts) > 1 else ""
        text = templates.get(name)
        if text is None:
            suffix = f" (есть: {', '.join(names)})" if names else ""
            ui.print(f"❌ шаблон не найден: {name}{suffix}")
            return CommandResult()
        prompt = text + ("\n\n" + extra if extra else "")
        ui.print(f"📄 шаблон: {name}")
        return CommandResult(prompt=prompt)
