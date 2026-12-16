"""Команды сессий: /session, /jobs, /kill."""
from __future__ import annotations

import time
from datetime import datetime

from .base import Command, CommandResult


class SessionCommand(Command):
    name = "/session"

    def execute(self, app, history, args):
        sub = args.strip()
        ui = app.ui
        if sub.startswith("list"):
            rows = app.session.list_saved()
            if not rows:
                ui.print("📭 сохранённых сессий нет")
                return CommandResult()
            table_rows = [
                (r["id"] + ("  ← текущая" if r["current"] else ""), r["created"], str(r["lines"]), "есть" if r["has_diffs"] else "—")
                for r in rows
            ]
            ui.console.print(ui.table("Сессии", ["id", "создана", "реплик", "файлы"], table_rows))
            return CommandResult()
        if sub.startswith("load"):
            sid = sub[4:].strip()
            if not sid:
                ui.print("использование: /session load <id>")
                return CommandResult()
            messages = app.session.load_saved_messages(sid)
            if messages is None:
                ui.print(f"❌ сессия не найдена: {sid}")
                return CommandResult()
            ui.print(f"✅ загружена сессия {sid}: сообщений {len(messages)}")
            return CommandResult(history=app.agent.build_history() + messages)
        if sub.startswith("delete"):
            sid = sub[6:].strip()
            if not sid:
                ui.print("использование: /session delete <id>")
                return CommandResult()
            if sid == app.session.id:
                ui.print("❌ нельзя удалить текущую сессию")
                return CommandResult()
            target = (app.session.sessions_dir / sid).resolve()
            try:
                target.relative_to(app.session.sessions_dir.resolve())
            except ValueError:
                ui.print("❌ неверный id")
                return CommandResult()
            if not target.exists():
                ui.print(f"❌ сессия не найдена: {sid}")
                return CommandResult()
            if ui.confirm(f"  ⚠️  удалить сессию {sid} ({target})?", default=False):
                ui.print(app.session.delete_saved(sid))
            return CommandResult()

        elapsed = int(time.time() - app.session.start)
        rows = [
            ("начало", datetime.fromtimestamp(app.session.start).strftime("%Y-%m-%d %H:%M:%S")),
            ("прошло", f"{elapsed // 60} мин {elapsed % 60} с"),
            ("ходов", str(app.session.turns)),
            ("токенов (оценка)", str(app.session.tokens_est)),
            ("стоимость (оценка, ₽)", f"{app.session.tokens_est / 1000 * app.config.rate_rub_per_1k_tokens:.4f} ₽ (тариф {app.config.rate_rub_per_1k_tokens} ₽/1K)"),
            ("логи", str(app.session.dir())),
        ]
        t = ui.table(f"Сессия {app.session.id}", ["Параметр", "Значение"], rows)
        t.show_header = False
        ui.console.print(t)
        return CommandResult()


class JobsCommand(Command):
    name = "/jobs"

    def execute(self, app, history, args):
        app.ui.print(app.runner.jobs_report())
        return CommandResult()


class KillCommand(Command):
    name = "/kill"

    def execute(self, app, history, args):
        app.ui.print(app.runner.kill(args))
        return CommandResult()
