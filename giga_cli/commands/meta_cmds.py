"""Мета-команды: справка, сессия, модель, режимы, диагностика, окружение."""
from __future__ import annotations

import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

from .base import Command, CommandResult
from ..constants import KNOWN_MODELS, PERM_ALLOW_DEFAULT, PERM_DENY_DEFAULT, VERSION
from ..help import HELP_TEXT, HELP_TEXT_EN
from ..input_ux import KEYBINDINGS
from ..security import BLACKLIST_RE
from ..selector import Choice
from ..session import parse_dialog_file
from ..themes import THEMES
from ..updater import PACKAGE_NAME, PyPIReleaseChecker, is_newer
from ..utils import which


class HelpCommand(Command):
    name = "/help"

    def execute(self, app, history, args):
        app.ui.show_help(HELP_TEXT_EN if app.ui.lang == "en" else HELP_TEXT)
        return CommandResult()


class ExitCommand(Command):
    name = "/exit"
    aliases = ("/quit",)

    def execute(self, app, history, args):
        return CommandResult(should_exit=True)


class ClearCommand(Command):
    name = "/clear"

    def execute(self, app, history, args):
        app.session.steps.clear()
        app.ui._steps_hint_shown = False
        app.ui.clear()
        app.ui.print(app.ui.tr("clear_done"))
        return CommandResult(history=app.agent.build_history())


class ResetCommand(Command):
    name = "/reset"

    def execute(self, app, history, args):
        app.session.snapshots.clear()
        app.session.edit_stack.clear()
        app.session.context_files.clear()
        app.session.steps.clear()
        app.session.tokens_est = 0
        app.ui.print(app.ui.tr("reset_done"))
        return CommandResult(history=app.agent.build_history())


class NewCommand(Command):
    name = "/new"

    def execute(self, app, history, args):
        app.session.new()
        app.ui._steps_hint_shown = False
        app.session.log_event("start", f"mode={app.config.mode} plan={app.config.plan_mode} workdir={app.workdir}")
        app.ui.print(app.ui.tr("new_session", id=app.session.id))
        return CommandResult(history=app.agent.build_history())


class CompactCommand(Command):
    name = "/compact"

    def execute(self, app, history, args):
        ui = app.ui
        ui.print(ui.tr("compact_started"))
        try:
            summary = app.llm.complete(
                [{"role": "system", "content": ui.tr("compact_system")}] + history[1:],
                max_tokens=900,
                temperature=0.3,
            )
        except Exception as e:
            ui.print(ui.tr("compact_failed", error=app.masker.mask(str(e))[:200]))
            return CommandResult()
        new_history = [history[0], {"role": "user", "content": ui.tr("compact_summary", summary=summary)}]
        app.session.log_event("compact", f"{len(history)} → 2 messages")
        ui.print(ui.tr("compact_done"))
        return CommandResult(history=new_history)


class ExportCommand(Command):
    name = "/export"

    def execute(self, app, history, args):
        target_name = args.strip() or f"giga_session_{app.session.id}.md"
        target = app.guard.resolve(target_name)
        if target is None:
            app.ui.print(app.ui.tr("export_outside"))
            return CommandResult()
        if app.guard.is_protected(target_name):
            app.ui.print(app.ui.tr("export_protected", path=target_name))
            return CommandResult()
        try:
            count = app.session.export_markdown(target)
            app.ui.print(app.ui.tr("export_done", target=target, count=count))
        except Exception as e:
            app.ui.print(f"❌ {e}")
        return CommandResult()


class ImportCommand(Command):
    name = "/import"

    def execute(self, app, history, args):
        ui = app.ui
        path = args.strip()
        if not path:
            ui.print(ui.tr("import_usage"))
            return CommandResult()
        target = app.guard.resolve(path)
        if target is None or not target.exists() or not target.is_file():
            ui.print(ui.tr("import_not_found", path=path))
            return CommandResult()
        try:
            messages = parse_dialog_file(target)
        except Exception as e:
            ui.print(ui.tr("import_parse_error", error=e))
            return CommandResult()
        if not messages:
            ui.print(ui.tr("import_empty"))
            return CommandResult()
        app.session.log_event("import", f"{path}: {len(messages)} messages")
        ui.print(ui.tr("import_done", count=len(messages), path=path))
        return CommandResult(history=history + messages)


class ConstitutionCommand(Command):
    name = "/constitution"

    def execute(self, app, history, args):
        ui = app.ui
        target = app.store.constitution_file
        sub = args.strip().lower()
        if sub in ("", "show"):
            if not target.exists():
                ui.print(ui.tr("constitution_none", path=target))
                return CommandResult()
            ui.print(ui.tr("constitution_file", path=target))
            ui.print(target.read_text(encoding="utf-8"))
            return CommandResult()
        if sub == "setup":
            from ..constitution import run_constitution_interview

            if run_constitution_interview(app, target):
                app.agent.refresh_system_prompt(history)
                app.config.constitution_prompted = True
                try:
                    app.store.save(app.config)
                except Exception:
                    pass
            return CommandResult()
        ui.print(ui.tr("constitution_usage"))
        return CommandResult()


class ConfigCommand(Command):
    name = "/config"

    def execute(self, app, history, args):
        config_file = app.config.config_file
        if config_file.exists():
            app.ui.print(config_file.read_text(encoding="utf-8"))
        else:
            app.ui.print(app.ui.tr("config_missing"))
        return CommandResult()


class UpdateCommand(Command):
    """/update — проверка последней версии на PyPI и установка обновления через pip."""

    name = "/update"

    def __init__(self, checker=None):
        self.checker = checker or PyPIReleaseChecker()

    def execute(self, app, history, args):
        ui = app.ui
        latest = self.checker.latest_version()
        if latest is None:
            ui.print(ui.tr("update_failed", version=VERSION, package=PACKAGE_NAME))
            ui.print(ui.tr("update_hint"))
            return CommandResult()
        if not is_newer(latest, VERSION):
            ui.print(ui.tr("update_latest", version=VERSION))
            return CommandResult()
        ui.print(ui.tr("update_available", current=VERSION, latest=latest))
        if ui.confirm(ui.tr("update_confirm"), default=False):
            app.run_shell("pip install -U giga-cli")
        return CommandResult()


class BugCommand(Command):
    name = "/bug"

    def execute(self, app, history, args):
        app.store.ensure_dirs()
        report = app.store.reports_dir / f"bug_{app.session.id}"
        report.mkdir(parents=True, exist_ok=True)
        try:
            for fname in ("transcript.jsonl", "commands.log"):
                src = app.session.dir() / fname
                if src.exists():
                    shutil.copy(src, report / fname)
            app.ui.print(app.ui.tr("bug_done", report=report))
        except Exception as e:
            app.ui.print(f"❌ {e}")
        return CommandResult()


class FeedbackCommand(Command):
    name = "/feedback"

    def execute(self, app, history, args):
        try:
            with (app.store.config_dir / "feedback.log").open("a", encoding="utf-8") as f:
                f.write(f"{datetime.now().isoformat()} {app.masker.mask(args)}\n")
            app.ui.print(app.ui.tr("feedback_done"))
        except Exception as e:
            app.ui.print(f"❌ {e}")
        return CommandResult()


class ApplyCommand(Command):
    name = "/apply"

    def execute(self, app, history, args):
        app.ui.print(app.ui.tr("apply_note"))
        return CommandResult()


class ThemeCommand(Command):
    """/theme [list|auto|dark|light] — выбор темы TUI с сохранением в конфиг."""

    name = "/theme"

    def execute(self, app, history, args):
        value = args.strip().lower()
        ui = app.ui
        if not value:
            current = app.config.theme
            mark = ui.tr("current_mark")
            options = [
                Choice(name, f"{name} — {ui.tr('theme_desc_' + name)}{mark if name == current else ''}")
                for name in THEMES
            ]
            selected = ui.select(ui.tr("choose_theme"), options, default=current)
            if selected is None:
                return CommandResult()
            value = selected
        elif value == "list":
            rows = [
                (name, ui.tr("theme_desc_" + name), ui.tr("current_mark").strip() if name == app.config.theme else "")
                for name in THEMES
            ]
            ui.console.print(ui.table(
                ui.tr("theme_list_title"),
                [ui.tr("theme_col_name"), ui.tr("theme_col_desc"), ui.tr("theme_col_choice")],
                rows,
            ))
            ui.print(ui.tr("theme_usage"))
            return CommandResult()
        if value not in THEMES:
            ui.print(ui.tr("theme_unknown", names=", ".join(THEMES)))
            return CommandResult()
        app.config.theme = value
        app.store.save(app.config)
        ui.apply_theme(value)
        app.session.log_event("theme", value)
        ui.print(ui.tr("theme_set", value=value))
        return CommandResult()


class FontCommand(Command):
    """/font — шрифт задаётся настройками терминала, CLI не может его менять."""

    name = "/font"

    def execute(self, app, history, args):
        app.ui.print(app.ui.tr("font_note"))
        return CommandResult()


class KeybindingsCommand(Command):
    """/keybindings — таблица текущих горячих клавиш."""

    name = "/keybindings"

    def execute(self, app, history, args):
        ui = app.ui
        rows = [(key, ui.tr(action_key)) for key, action_key in KEYBINDINGS]
        ui.console.print(ui.table(
            ui.tr("keybindings_title"),
            [ui.tr("keybindings_col_key"), ui.tr("keybindings_col_action")],
            rows,
        ))
        if args.strip().lower() == "edit":
            ui.print(ui.tr("keybindings_edit_note"))
        return CommandResult()


class LangCommand(Command):
    name = "/lang"

    def execute(self, app, history, args):
        ui = app.ui
        value = args.strip().lower()
        if not value:
            current = app.config.lang
            mark = ui.tr("current_mark")
            options = [
                Choice("ru", ui.tr("lang_ru_label") + (mark if current == "ru" else "")),
                Choice("en", ui.tr("lang_en_label") + (mark if current == "en" else "")),
            ]
            selected = ui.select(ui.tr("choose_language"), options, default=current)
            if selected is None:
                return CommandResult()
            value = selected
        elif value not in ("ru", "en"):
            ui.print(ui.tr("lang_usage"))
            return CommandResult()
        app.config.lang = value
        app.store.save(app.config)
        ui.set_language(value)
        app.agent.refresh_system_prompt(history)
        ui.print(ui.tr("lang_set", lang=value))
        return CommandResult()


class ModelCommand(Command):
    name = "/model"

    def execute(self, app, history, args):
        ui = app.ui
        value = args.strip()
        if not value:
            current = app.config.model
            mark = ui.tr("current_mark")
            options = [Choice(name, name + (mark if name == current else "")) for name in KNOWN_MODELS]
            selected = ui.select(ui.tr("choose_model"), options, default=current)
            if selected is None:
                return CommandResult()
            value = selected
        if value == "list":
            rows = [
                (name, "✅" if info["vision"] else "—", info["desc"] + (ui.tr("current_mark") if name == app.config.model else ""))
                for name, info in KNOWN_MODELS.items()
            ]
            ui.console.print(ui.table(
                ui.tr("model_list_title"),
                [ui.tr("model_col_name"), ui.tr("model_col_vision"), ui.tr("model_col_note")],
                rows,
            ))
            return CommandResult()
        if value not in KNOWN_MODELS:
            ui.print(ui.tr("model_unknown", value=value, names=", ".join(KNOWN_MODELS)))
            return CommandResult()
        app.config.model = value
        app.llm.model = value
        app.store.save(app.config)
        ui.print(ui.tr("model_set", value=value))
        return CommandResult()


class ModeCommand(Command):
    name = "/mode"

    def execute(self, app, history, args):
        value = args.strip().lower()
        config = app.config
        ui = app.ui
        if not value:
            current = config.mode
            mark = ui.tr("current_mark")
            options = [
                Choice(mode, f"{mode} — {ui.tr('mode_desc_' + mode)}{mark if mode == current else ''}")
                for mode in ("ask", "full-auto", "read-only")
            ]
            selected = ui.select(ui.tr("choose_mode"), options, default=current)
            if selected is None:
                return CommandResult()
            config.mode = selected
            app.store.save(config)
            ui.print(ui.tr("mode_set", value=selected))
            return CommandResult()
        if value in ("ask", "full-auto", "read-only"):
            config.mode = value
            app.store.save(config)
            ui.print(ui.tr("mode_set", value=value))
        elif value in ("plan", "plan on"):
            config.plan_mode = True
            app.session.log_event("plan", "on")
            ui.print(ui.tr("mode_plan_on"))
        elif value == "plan off":
            config.plan_mode = False
            app.session.log_event("plan", "off")
            ui.print(ui.tr("mode_plan_off"))
        elif value == "lang ru":
            config.lang = "ru"
            app.store.save(config)
            ui.set_language("ru")
            app.agent.refresh_system_prompt(history)
            ui.print(ui.tr("lang_set", lang="ru"))
        elif value == "lang en":
            config.lang = "en"
            app.store.save(config)
            ui.set_language("en")
            app.agent.refresh_system_prompt(history)
            ui.print(ui.tr("lang_set", lang="en"))
        else:
            ui.print(ui.tr("mode_usage"))
        return CommandResult()


class PlanCommand(Command):
    name = "/plan"

    def execute(self, app, history, args):
        ui = app.ui
        value = args.strip().lower()
        if value in ("off", "0", "выкл"):
            app.config.plan_mode = False
        elif value in ("on", "1", "вкл", ""):
            app.config.plan_mode = True
        else:
            ui.print(ui.tr("plan_usage"))
            return CommandResult()
        app.session.log_event("plan", "on" if app.config.plan_mode else "off")
        state = ui.tr("plan_enabled" if app.config.plan_mode else "plan_disabled")
        ui.print(ui.tr("plan_state", state=state))
        return CommandResult()


class ReadOnlyCommand(Command):
    name = "/read-only"

    def execute(self, app, history, args):
        app.config.mode = "read-only"
        app.store.save(app.config)
        app.ui.print(app.ui.tr("readonly_set"))
        return CommandResult()


class FullAutoCommand(Command):
    name = "/full-auto"

    def execute(self, app, history, args):
        app.config.mode = "full-auto"
        app.store.save(app.config)
        app.ui.print(app.ui.tr("fullauto_set"))
        return CommandResult()


class PermissionsCommand(Command):
    """/permissions [allow|deny|remove <шаблон> | reset | edit] — просмотр и правка правил."""

    name = "/permissions"

    def execute(self, app, history, args):
        parts = args.strip().split(None, 1)
        sub = parts[0].lower() if parts else ""
        rest = parts[1].strip().strip('"').strip("'") if len(parts) > 1 else ""
        config = app.config
        ui = app.ui

        if not sub or sub == "show":
            rows = [
                (ui.tr("perm_allow_row"), ", ".join(config.perm_allow) or "—"),
                (ui.tr("perm_deny_row"), ", ".join(config.perm_deny) or "—"),
                (ui.tr("perm_ask_row"), ui.tr("perm_ask_rules")),
                (ui.tr("perm_blacklist_row"), ui.tr("perm_blacklist_rules", count=len(BLACKLIST_RE))),
            ]
            ui.console.print(ui.table(
                ui.tr("permissions_title"),
                [ui.tr("perm_col_level"), ui.tr("perm_col_rules")],
                rows,
            ))
            ui.print(ui.tr("permissions_hint"))
            return CommandResult()

        if sub == "edit":
            ui.print(ui.tr("permissions_edit_1", file=config.config_file))
            ui.print(ui.tr("permissions_edit_2"))
            ui.print(ui.tr("permissions_edit_3"))
            return CommandResult()

        if sub in ("allow", "deny"):
            if not rest:
                ui.print(ui.tr("permissions_need_pattern", sub=sub))
                return CommandResult()
            if sub == "allow":
                if rest in config.perm_deny:
                    config.perm_deny.remove(rest)
                if rest not in config.perm_allow:
                    config.perm_allow.append(rest)
                message = ui.tr("permissions_allow_set", pattern=rest)
            else:
                if rest in config.perm_allow:
                    config.perm_allow.remove(rest)
                if rest not in config.perm_deny:
                    config.perm_deny.append(rest)
                message = ui.tr("permissions_deny_set", pattern=rest)
            app.store.save(config)
            app.session.log_event("permissions", f"{sub} {rest}")
            ui.print(message)
            return CommandResult()

        if sub == "remove":
            if not rest:
                ui.print(ui.tr("permissions_remove_usage"))
                return CommandResult()
            removed = False
            for bucket in (config.perm_allow, config.perm_deny):
                if rest in bucket:
                    bucket.remove(rest)
                    removed = True
            if removed:
                app.store.save(config)
                app.session.log_event("permissions", f"remove {rest}")
                ui.print(ui.tr("permissions_removed", pattern=rest))
            else:
                ui.print(ui.tr("permissions_not_found", pattern=rest))
            return CommandResult()

        if sub == "reset":
            config.perm_allow = list(PERM_ALLOW_DEFAULT)
            config.perm_deny = list(PERM_DENY_DEFAULT)
            app.store.save(config)
            app.session.log_event("permissions", "reset")
            ui.print(ui.tr("permissions_reset"))
            return CommandResult()

        ui.print(ui.tr("permissions_usage"))
        return CommandResult()


class DoctorCommand(Command):
    name = "/doctor"

    def execute(self, app, history, args):
        ui = app.ui
        cfg = app.config
        rows = [
            (ui.tr("doctor_version"), VERSION),
            ("python", sys.version.split()[0]),
            ("openai / rich / dotenv", f"{_pkg_version('openai')} / {_pkg_version('rich')} / {_pkg_version('dotenv')}"),
            (ui.tr("doctor_workdir"), str(app.workdir)),
            (ui.tr("doctor_writable"), ui.tr("doctor_yes") if _writable(app.workdir) else ui.tr("doctor_no")),
            (ui.tr("doctor_config"), str(cfg.config_file) + ("" if cfg.config_file.exists() else ui.tr("doctor_defaults"))),
            (ui.tr("doctor_key"), _key_status(app)),
            (ui.tr("doctor_model"), cfg.model),
            (ui.tr("doctor_network"), _net_check(app)),
            ("git", which("git") or ui.tr("doctor_no_git")),
            ("gh (GitHub CLI)", which("gh") or ui.tr("doctor_no_gh")),
            ("ruff", which("ruff") or ui.tr("doctor_no_ruff")),
            (ui.tr("doctor_sandbox"), ui.tr("doctor_sandbox_value")),
            (ui.tr("doctor_blacklist"), ui.tr("doctor_blacklist_rules", count=len(BLACKLIST_RE))),
            (ui.tr("doctor_permissions"), f"allow={len(cfg.perm_allow)}, deny={len(cfg.perm_deny)}"),
            (ui.tr("doctor_outbound"), ", ".join(cfg.outbound_allow) or ui.tr("doctor_outbound_none")),
        ]
        t = ui.table(ui.tr("doctor_title"), [ui.tr("doctor_col_check"), ui.tr("doctor_col_result")], rows)
        t.show_header = True
        ui.console.print(t)
        return CommandResult()


def _pkg_version(pkg: str) -> str:
    try:
        return __import__(pkg).__version__
    except Exception:
        return "?"


def _writable(path: Path) -> bool:
    try:
        probe = Path(path) / ".giga_write_test"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True
    except Exception:
        return False


def _key_status(app) -> str:
    key = os.environ.get("GIGACHAT_API_KEY") or ""
    if len(key) > 8:
        return app.ui.tr("key_present", masked=app.masker.mask(key[:4] + "…" + key[-4:]))
    return app.ui.tr("key_missing")


def _net_check(app) -> str:
    try:
        app.llm.complete([{"role": "user", "content": "hi"}], max_tokens=1)
        return app.ui.tr("net_ok")
    except Exception as e:
        return f"❌ {app.masker.mask(str(e))[:120]}"


BUILTIN_META_COMMANDS = [
    HelpCommand(),
    ExitCommand(),
    ClearCommand(),
    ResetCommand(),
    NewCommand(),
    CompactCommand(),
    ExportCommand(),
    ImportCommand(),
    ConstitutionCommand(),
    ConfigCommand(),
    UpdateCommand(),
    BugCommand(),
    FeedbackCommand(),
    ApplyCommand(),
    ThemeCommand(),
    FontCommand(),
    KeybindingsCommand(),
    LangCommand(),
    ModelCommand(),
    ModeCommand(),
    PlanCommand(),
    ReadOnlyCommand(),
    FullAutoCommand(),
    PermissionsCommand(),
    DoctorCommand(),
]
