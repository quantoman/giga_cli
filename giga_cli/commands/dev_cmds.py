"""Команды запуска и инструментов проекта: /run, /test, /lint, /fmt, /git, /github."""
from __future__ import annotations

import importlib.util
import subprocess
import sys

from .base import Command, CommandResult
from ..project import CommitTemplate
from ..utils import which


def _py_exe(*args: str) -> str:
    """Команда через текущий интерпретатор Python (корректно с пробелами в пути)."""
    return subprocess.list2cmdline([sys.executable, *args])


def _has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except Exception:
        return False


class RunCommand(Command):
    name = "/run"

    def execute(self, app, history, args):
        if not args.strip():
            app.ui.print("укажи команду: /run <команда>")
            return CommandResult()
        app.run_shell(args.strip())
        return CommandResult()


class TestCommand(Command):
    name = "/test"

    def execute(self, app, history, args):
        command, hint = detect_test_command(app.workdir, args.strip())
        if command:
            app.run_shell(command)
        else:
            app.ui.print(hint)
        return CommandResult()


class LintCommand(Command):
    name = "/lint"

    def execute(self, app, history, args):
        if (app.workdir / "pyproject.toml").exists():
            if not _has_module("ruff"):
                app.ui.print("❌ ruff не установлен: " + _py_exe("-m", "pip", "install", "ruff"))
                return CommandResult()
            app.run_shell(_py_exe("-m", "ruff", "check", "."))
        elif (app.workdir / "package.json").exists():
            if not which("npx"):
                app.ui.print("❌ npx не найден (нужен Node.js)")
                return CommandResult()
            app.run_shell("npx eslint .")
        else:
            app.ui.print("❓ линтер не определён (нет pyproject.toml/package.json)")
        return CommandResult()


class FmtCommand(Command):
    name = "/fmt"

    def execute(self, app, history, args):
        if (app.workdir / "pyproject.toml").exists():
            if not _has_module("ruff"):
                app.ui.print("❌ ruff не установлен: " + _py_exe("-m", "pip", "install", "ruff"))
                return CommandResult()
            app.run_shell(_py_exe("-m", "ruff", "format", "."))
        elif (app.workdir / "package.json").exists():
            if not which("npx"):
                app.ui.print("❌ npx не найден (нужен Node.js)")
                return CommandResult()
            app.run_shell("npx prettier --write .")
        else:
            app.ui.print("❓ форматтер не определён")
        return CommandResult()


class GitCommand(Command):
    name = "/git"

    def execute(self, app, history, args):
        ui = app.ui
        if not which("git"):
            ui.print("❌ git не установлен. Поставить: winget install Git.Git")
            return CommandResult()
        sub = args.strip() or "status"
        parts = sub.split(None, 1)
        action = parts[0].lower()
        rest = parts[1].strip() if len(parts) > 1 else ""
        if action in ("status", "diff", "log", "branch"):
            app.run_shell("git " + sub)
        elif action == "commit":
            msg = rest
            if msg.startswith("-m"):
                msg = msg[2:].strip()
            msg = msg.strip().strip('"').strip("'")
            if not msg:
                msg = CommitTemplate(app.workdir).load(app.session.id)
            app.run_shell(f'git commit -m "{msg}"')
        elif action == "push":
            if ui.confirm("  ⚠️  git push в origin?", default=False):
                app.run_shell("git " + sub)
        else:
            ui.print("git: status | diff [args] | log [args] | branch [args] | commit [-m] [сообщение] | push [args]")
        return CommandResult()


class GithubCommand(Command):
    name = "/github"

    def execute(self, app, history, args):
        if not which("gh"):
            app.ui.print("❌ GitHub CLI (gh) не установлен. Поставить: winget install GitHub.cli")
            return CommandResult()
        sub = args.strip()
        if sub.startswith("pr create"):
            app.run_shell("gh pr create --fill")
        elif sub in ("pr list", "pr", ""):
            app.run_shell("gh pr list")
        elif sub.startswith("issue"):
            app.run_shell("gh " + sub)
        else:
            app.run_shell("gh " + sub)
        return CommandResult()


def detect_test_command(workdir, filter_str: str) -> tuple[str, str]:
    """Возвращает (команда, подсказка). Команда пустая, если тесты не найдены/нет инструмента."""
    if (
        (workdir / "pyproject.toml").exists()
        or (workdir / "pytest.ini").exists()
        or list(workdir.glob("test_*.py"))
        or list(workdir.glob("*_test.py"))
    ):
        if not _has_module("pytest"):
            return "", "❌ pytest не установлен: " + _py_exe("-m", "pip", "install", "pytest")
        command = _py_exe("-m", "pytest")
        if filter_str:
            command += " " + filter_str
        return command, ""
    if (workdir / "package.json").exists():
        if not which("npm"):
            return "", "❌ npm не найден (нужен Node.js)"
        return ("npm test " + filter_str).strip(), ""
    if (workdir / "go.mod").exists():
        return ("go test ./... " + filter_str).strip(), ""
    return "", "❓ не нашёл тестов. Подскажи команду: /run pytest -q"
