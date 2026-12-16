"""Мета-команды: справка, сессия, модель, режимы, диагностика, окружение."""
from __future__ import annotations

import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

from .base import Command, CommandResult
from ..constants import KNOWN_MODELS, PERM_ALLOW_DEFAULT, PERM_DENY_DEFAULT, VERSION
from ..help import HELP_TEXT
from ..input_ux import KEYBINDINGS
from ..security import BLACKLIST_RE
from ..session import parse_dialog_file
from ..themes import THEMES
from ..updater import PACKAGE_NAME, PyPIReleaseChecker, is_newer
from ..utils import which


class HelpCommand(Command):
    name = "/help"

    def execute(self, app, history, args):
        app.ui.show_help(HELP_TEXT)
        return CommandResult()


class ExitCommand(Command):
    name = "/exit"
    aliases = ("/quit",)

    def execute(self, app, history, args):
        return CommandResult(should_exit=True)


class ClearCommand(Command):
    name = "/clear"

    def execute(self, app, history, args):
        app.ui.clear()
        app.ui.print("🗑  история очищена")
        return CommandResult(history=app.agent.build_history())


class ResetCommand(Command):
    name = "/reset"

    def execute(self, app, history, args):
        app.session.snapshots.clear()
        app.session.edit_stack.clear()
        app.session.context_files.clear()
        app.session.tokens_est = 0
        app.ui.print("🔄 сессия сброшена (история, планировщик, контекст)")
        return CommandResult(history=app.agent.build_history())


class NewCommand(Command):
    name = "/new"

    def execute(self, app, history, args):
        app.session.new()
        app.session.log_event("start", f"mode={app.config.mode} plan={app.config.plan_mode} workdir={app.workdir}")
        app.ui.print(f"🆕 новая сессия: {app.session.id}")
        return CommandResult(history=app.agent.build_history())


class CompactCommand(Command):
    name = "/compact"

    def execute(self, app, history, args):
        ui = app.ui
        ui.print("  🗜  суммаризирую диалог…")
        try:
            summary = app.llm.complete(
                [{
                    "role": "system",
                    "content": (
                        "Сделай краткую сводку диалога для продолжения работы: факты, имена функций/файлов, "
                        "решения, открытые вопросы. 800 слов максимум. На русском."
                    ),
                }] + history[1:],
                max_tokens=900,
                temperature=0.3,
            )
        except Exception as e:
            ui.print(f"  ❌ не вышло: {app.masker.mask(str(e))[:200]}")
            return CommandResult()
        new_history = [history[0], {"role": "user", "content": f"🗜 Сводка предыдущего диалога:\n\n{summary}"}]
        app.session.log_event("compact", f"{len(history)} → 2 сообщения")
        ui.print("  ✅ контекст сжат (сводка вместо полной истории)")
        return CommandResult(history=new_history)


class ExportCommand(Command):
    name = "/export"

    def execute(self, app, history, args):
        target_name = args.strip() or f"giga_session_{app.session.id}.md"
        target = app.guard.resolve(target_name)
        if target is None:
            app.ui.print("❌ путь вне рабочей папки")
            return CommandResult()
        if app.guard.is_protected(target_name):
            app.ui.print(f"❌ защищённый файл {target_name}: экспорт в него запрещён")
            return CommandResult()
        try:
            count = app.session.export_markdown(target)
            app.ui.print(f"✅ экспорт: {target} ({count} строк)")
        except Exception as e:
            app.ui.print(f"❌ {e}")
        return CommandResult()


class ImportCommand(Command):
    name = "/import"

    def execute(self, app, history, args):
        path = args.strip()
        if not path:
            app.ui.print("использование: /import <файл.md|файл.json>")
            return CommandResult()
        target = app.guard.resolve(path)
        if target is None or not target.exists() or not target.is_file():
            app.ui.print(f"❌ файл не найден (или вне рабочей папки): {path}")
            return CommandResult()
        try:
            messages = parse_dialog_file(target)
        except Exception as e:
            app.ui.print(f"❌ не разобрал файл: {e}")
            return CommandResult()
        if not messages:
            app.ui.print("⚠️ в файле не нашёл реплик диалога")
            return CommandResult()
        app.session.log_event("import", f"{path}: {len(messages)} сообщений")
        app.ui.print(f"✅ импортировано сообщений: {len(messages)} из {path}")
        return CommandResult(history=history + messages)


class ConfigCommand(Command):
    name = "/config"

    def execute(self, app, history, args):
        config_file = app.config.config_file
        if config_file.exists():
            app.ui.print(config_file.read_text(encoding="utf-8"))
        else:
            app.ui.print("конфиг не создан — дефолты (создаётся при первом /model или /mode)")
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
            ui.print(
                f"установлена версия {VERSION}. Не удалось проверить PyPI "
                f"(пакет {PACKAGE_NAME} мог ещё не опубликоваться)."
            )
            ui.print("Обновление из исходников: git pull в папке проекта · после публикации: pip install -U giga-cli")
            return CommandResult()
        if not is_newer(latest, VERSION):
            ui.print(f"✅ установлена последняя версия: {VERSION}")
            return CommandResult()
        ui.print(f"Доступно обновление: {VERSION} → {latest}")
        if ui.confirm("  установить через pip install -U giga-cli?", default=False):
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
            app.ui.print(f"✅ баг-репорт: {report} (приложи к issue)")
        except Exception as e:
            app.ui.print(f"❌ {e}")
        return CommandResult()


class FeedbackCommand(Command):
    name = "/feedback"

    def execute(self, app, history, args):
        try:
            with (app.store.config_dir / "feedback.log").open("a", encoding="utf-8") as f:
                f.write(f"{datetime.now().isoformat()} {app.masker.mask(args)}\n")
            app.ui.print("✅ фидбек сохранён в ~/.giga/feedback.log")
        except Exception as e:
            app.ui.print(f"❌ {e}")
        return CommandResult()


class ApplyCommand(Command):
    name = "/apply"

    def execute(self, app, history, args):
        app.ui.print("✅ правки применяются сразу при подтверждении; /apply не нужен")
        return CommandResult()


class ThemeCommand(Command):
    """/theme [list|auto|dark|light] — выбор темы TUI с сохранением в конфиг."""

    name = "/theme"

    def execute(self, app, history, args):
        value = args.strip().lower()
        ui = app.ui
        if not value or value == "list":
            rows = [
                (name, spec.description, "← текущая" if name == app.config.theme else "")
                for name, spec in THEMES.items()
            ]
            ui.console.print(ui.table("Темы TUI", ["Имя", "Описание", "Выбор"], rows))
            ui.print("использование: /theme auto|dark|light")
            return CommandResult()
        if value not in THEMES:
            ui.print("❌ неизвестная тема. Доступно: " + ", ".join(THEMES))
            return CommandResult()
        app.config.theme = value
        app.store.save(app.config)
        ui.apply_theme(value)
        app.session.log_event("theme", value)
        ui.print(f"✅ тема: {value}")
        return CommandResult()


class FontCommand(Command):
    """/font — шрифт задаётся настройками терминала, CLI не может его менять."""

    name = "/font"

    def execute(self, app, history, args):
        app.ui.print(
            "Шрифт и его размер задаются настройками терминала "
            "(например, Windows Terminal: Параметры → Профили → Шрифт). CLI не может менять шрифт консоли."
        )
        return CommandResult()


class KeybindingsCommand(Command):
    """/keybindings — таблица текущих горячих клавиш."""

    name = "/keybindings"

    def execute(self, app, history, args):
        app.ui.console.print(app.ui.table("Горячие клавиши", ["Клавиша", "Действие"], list(KEYBINDINGS)))
        if args.strip().lower() == "edit":
            app.ui.print("Переназначение клавиш пока встроенное; файл кастома появится позже.")
        return CommandResult()


class LangCommand(Command):
    name = "/lang"

    def execute(self, app, history, args):
        lang = args.strip().lower()
        if lang not in ("ru", "en"):
            app.ui.print(f"текущий язык: {app.config.lang}  ·  /lang ru|en")
            return CommandResult()
        app.config.lang = lang
        app.store.save(app.config)
        app.agent.refresh_system_prompt(history)
        app.ui.print(f"✅ язык: {lang}")
        return CommandResult()


class ModelCommand(Command):
    name = "/model"

    def execute(self, app, history, args):
        value = args.strip()
        ui = app.ui
        if not value:
            ui.print(f"текущая модель: [bold]{app.config.model}[/]")
            return CommandResult()
        if value == "list":
            rows = [
                (name, "✅" if info["vision"] else "—", info["desc"] + ("  ← текущая" if name == app.config.model else ""))
                for name, info in KNOWN_MODELS.items()
            ]
            ui.console.print(ui.table("Модели", ["Имя", "Vision", "Примечание"], rows))
            return CommandResult()
        if value not in KNOWN_MODELS:
            ui.print("❌ неизвестная модель. /model list — что доступно. (Можно вписать любую строку — сохраню.)")
        app.config.model = value
        app.llm.model = value
        app.store.save(app.config)
        ui.print(f"✅ модель: {value}")
        return CommandResult()


class ModeCommand(Command):
    name = "/mode"

    def execute(self, app, history, args):
        value = args.strip().lower()
        config = app.config
        ui = app.ui
        if not value:
            ui.print(f"режим: [bold]{config.mode}[/]  план: {'вкл' if config.plan_mode else 'выкл'}  язык: {config.lang}")
            return CommandResult()
        if value in ("ask", "full-auto", "read-only"):
            config.mode = value
            app.store.save(config)
            ui.print(f"✅ режим: {value}")
        elif value in ("plan", "plan on"):
            config.plan_mode = True
            app.session.log_event("plan", "on")
            ui.print("✅ план включён: сначала план, выполнение после «ок»")
        elif value == "plan off":
            config.plan_mode = False
            app.session.log_event("plan", "off")
            ui.print("✅ план выключен")
        elif value == "lang ru":
            config.lang = "ru"
            app.store.save(config)
            app.agent.refresh_system_prompt(history)
            ui.print("✅ язык: ru")
        elif value == "lang en":
            config.lang = "en"
            app.store.save(config)
            app.agent.refresh_system_prompt(history)
            ui.print("✅ язык: en")
        else:
            ui.print("mode: ask | full-auto | read-only | plan [on/off] | lang ru|en")
        return CommandResult()


class PlanCommand(Command):
    name = "/plan"

    def execute(self, app, history, args):
        value = args.strip().lower()
        if value in ("off", "0", "выкл"):
            app.config.plan_mode = False
        elif value in ("on", "1", "вкл", ""):
            app.config.plan_mode = True
        else:
            app.ui.print("использование: /plan [on|off]")
            return CommandResult()
        app.session.log_event("plan", "on" if app.config.plan_mode else "off")
        app.ui.print(f"✅ режим планирования: {'включён' if app.config.plan_mode else 'выключен'}")
        return CommandResult()


class ReadOnlyCommand(Command):
    name = "/read-only"

    def execute(self, app, history, args):
        app.config.mode = "read-only"
        app.store.save(app.config)
        app.ui.print("✅ режим: read-only")
        return CommandResult()


class FullAutoCommand(Command):
    name = "/full-auto"

    def execute(self, app, history, args):
        app.config.mode = "full-auto"
        app.store.save(app.config)
        app.ui.print("✅ режим: full-auto")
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
                ("allow (без спроса)", ", ".join(config.perm_allow) or "—"),
                ("deny (запрещено)", ", ".join(config.perm_deny) or "—"),
                ("ask (подтверждение)", "всё остальное (дефолт)"),
                ("чёрный список", f"{len(BLACKLIST_RE)} паттернов — всегда запрещено"),
            ]
            ui.console.print(ui.table("Права на команды", ["Уровень", "Правила"], rows))
            ui.print("изменение: /permissions allow|deny|remove <шаблон> · /permissions reset · /permissions edit")
            return CommandResult()

        if sub == "edit":
            ui.print(f"Правила хранятся в {config.config_file}")
            ui.print("Доступно: /permissions allow <шаблон> · deny <шаблон> · remove <шаблон> · reset")
            ui.print("Чёрный список опасных команд отключить нельзя (он в коде).")
            return CommandResult()

        if sub in ("allow", "deny"):
            if not rest:
                ui.print(f"укажи шаблон: /permissions {sub} <команда или шаблон>")
                return CommandResult()
            if sub == "allow":
                if rest in config.perm_deny:
                    config.perm_deny.remove(rest)
                if rest not in config.perm_allow:
                    config.perm_allow.append(rest)
                message = f"✅ allow: {rest}"
            else:
                if rest in config.perm_allow:
                    config.perm_allow.remove(rest)
                if rest not in config.perm_deny:
                    config.perm_deny.append(rest)
                message = f"✅ deny: {rest}"
            app.store.save(config)
            app.session.log_event("permissions", f"{sub} {rest}")
            ui.print(message)
            return CommandResult()

        if sub == "remove":
            if not rest:
                ui.print("укажи шаблон: /permissions remove <шаблон>")
                return CommandResult()
            removed = False
            for bucket in (config.perm_allow, config.perm_deny):
                if rest in bucket:
                    bucket.remove(rest)
                    removed = True
            if removed:
                app.store.save(config)
                app.session.log_event("permissions", f"remove {rest}")
                ui.print(f"✅ удалено правило: {rest}")
            else:
                ui.print(f"❌ правило не найдено: {rest}")
            return CommandResult()

        if sub == "reset":
            config.perm_allow = list(PERM_ALLOW_DEFAULT)
            config.perm_deny = list(PERM_DENY_DEFAULT)
            app.store.save(config)
            app.session.log_event("permissions", "reset")
            ui.print("✅ правила permissions сброшены к дефолтам")
            return CommandResult()

        ui.print("использование: /permissions [allow|deny|remove <шаблон> | reset | edit]")
        return CommandResult()


class DoctorCommand(Command):
    name = "/doctor"

    def execute(self, app, history, args):
        ui = app.ui
        rows = [
            ("версия CLI", VERSION),
            ("python", sys.version.split()[0]),
            ("openai / rich / dotenv", f"{_pkg_version('openai')} / {_pkg_version('rich')} / {_pkg_version('dotenv')}"),
            ("рабочая папка", str(app.workdir)),
            ("папка доступна для записи", "✅ да" if _writable(app.workdir) else "❌ нет"),
            ("конфиг", str(app.config.config_file) + ("" if app.config.config_file.exists() else " (дефолты)")),
            ("ключ GigaChat", _key_status(app)),
            ("модель", app.config.model),
            ("сеть до foundation-models.api.cloud.ru", _net_check(app)),
            ("git", which("git") or "не установлен (git-фичи отключены)"),
            ("gh (GitHub CLI)", which("gh") or "не установлен (PR/issues отключены)"),
            ("ruff", which("ruff") or "не установлен (format/lint для .py отключены)"),
            ("sandbox", "Windows: защита путей включена; Job Object — ⬜"),
            ("чёрный список команд", f"{len(BLACKLIST_RE)} паттернов (всегда запрещены)"),
            ("правила permissions", f"allow={len(app.config.perm_allow)}, deny={len(app.config.perm_deny)}"),
            ("outbound whitelist", ", ".join(app.config.outbound_allow) or "не задан (всё разрешено)"),
        ]
        t = ui.table("🩺 /doctor — диагностика", ["Проверка", "Результат"], rows)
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
        return "есть, " + app.masker.mask(key[:4] + "…" + key[-4:])
    return "❌ не задан"


def _net_check(app) -> str:
    try:
        app.llm.complete([{"role": "user", "content": "hi"}], max_tokens=1)
        return "✅ модель отвечает"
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
