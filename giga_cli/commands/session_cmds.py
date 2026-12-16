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
                ui.print(ui.tr("session_none"))
                return CommandResult()
            mark = ui.tr("session_current_mark")
            table_rows = [
                (r["id"] + (mark if r["current"] else ""), r["created"], str(r["lines"]), ui.tr("session_yes") if r["has_diffs"] else "—")
                for r in rows
            ]
            ui.console.print(ui.table(
                ui.tr("session_table_title"),
                [ui.tr("session_col_id"), ui.tr("session_col_created"), ui.tr("session_col_lines"), ui.tr("session_col_files")],
                table_rows,
            ))
            return CommandResult()
        if sub.startswith("load"):
            sid = sub[4:].strip()
            if not sid:
                ui.print(ui.tr("session_load_usage"))
                return CommandResult()
            messages = app.session.load_saved_messages(sid)
            if messages is None:
                ui.print(ui.tr("session_not_found", sid=sid))
                return CommandResult()
            ui.print(ui.tr("session_loaded", sid=sid, count=len(messages)))
            return CommandResult(history=app.agent.build_history() + messages)
        if sub.startswith("delete"):
            sid = sub[6:].strip()
            if not sid:
                ui.print(ui.tr("session_delete_usage"))
                return CommandResult()
            if sid == app.session.id:
                ui.print(ui.tr("session_cannot_delete_current"))
                return CommandResult()
            target = (app.session.sessions_dir / sid).resolve()
            try:
                target.relative_to(app.session.sessions_dir.resolve())
            except ValueError:
                ui.print(ui.tr("session_bad_id"))
                return CommandResult()
            if not target.exists():
                ui.print(ui.tr("session_not_found", sid=sid))
                return CommandResult()
            if ui.confirm(ui.tr("session_delete_confirm", sid=sid, target=target), default=False):
                ui.print(app.session.delete_saved(sid))
            return CommandResult()

        elapsed = int(time.time() - app.session.start)
        rate = app.config.rate_rub_per_1k_tokens
        cost = app.session.tokens_est / 1000 * rate
        rows = [
            (ui.tr("session_start"), datetime.fromtimestamp(app.session.start).strftime("%Y-%m-%d %H:%M:%S")),
            (ui.tr("session_elapsed"), ui.tr("session_minutes", m=elapsed // 60, s=elapsed % 60)),
            (ui.tr("session_turns"), str(app.session.turns)),
            (ui.tr("session_tokens"), str(app.session.tokens_est)),
            (ui.tr("session_cost"), ui.tr("session_cost_value", cost=cost, rate=rate)),
            (ui.tr("session_logs"), str(app.session.dir())),
        ]
        t = ui.table(ui.tr("session_title", sid=app.session.id), [ui.tr("session_col_param"), ui.tr("session_col_value")], rows)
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
