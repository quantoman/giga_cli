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
                ui.print(ui.tr("prompts_none"))
                return CommandResult()
            ui.print(ui.tr("prompts_list", names=", ".join(names)))
            ui.print(ui.tr("prompt_usage"))
            return CommandResult()

        parts = args.strip().split(None, 1)
        name = parts[0]
        extra = parts[1].strip() if len(parts) > 1 else ""
        text = templates.get(name)
        if text is None:
            suffix = ui.tr("prompt_available", names=", ".join(names)) if names else ""
            ui.print(ui.tr("prompt_not_found", name=name, suffix=suffix))
            return CommandResult()
        prompt = text + ("\n\n" + extra if extra else "")
        ui.print(ui.tr("prompt_found", name=name))
        return CommandResult(prompt=prompt)
