"""Команды запуска и инструментов проекта: /run, /test, /lint, /fmt, /git, /github."""
from __future__ import annotations

from .base import Command, CommandResult
from ..project import CommitTemplate
from ..utils import which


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
        command = detect_test_command(app.workdir, args.strip())
        if command:
            app.run_shell(command)
        else:
            app.ui.print("❓ не нашёл тестов. Подскажи команду: /run pytest -q")
        return CommandResult()


class LintCommand(Command):
    name = "/lint"

    def execute(self, app, history, args):
        if (app.workdir / "pyproject.toml").exists():
            app.run_shell("python -m ruff check .")
        elif (app.workdir / "package.json").exists():
            app.run_shell("npx eslint .")
        else:
            app.ui.print("❓ линтер не определён (нет pyproject.toml/package.json)")
        return CommandResult()


class FmtCommand(Command):
    name = "/fmt"

    def execute(self, app, history, args):
        if (app.workdir / "pyproject.toml").exists():
            app.run_shell("python -m ruff format .")
        elif (app.workdir / "package.json").exists():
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
        if sub in ("status", "diff", "log", "branch"):
            app.run_shell(f"git {sub}")
        elif sub.startswith("commit"):
            msg = sub[len("commit"):].strip().strip('"').strip("'")
            if not msg:
                msg = CommitTemplate(app.workdir).load(app.session.id)
            app.run_shell(f'git commit -m "{msg}"')
        elif sub == "push":
            if ui.confirm("  ⚠️  git push в origin?", default=False):
                app.run_shell("git push")
        else:
            ui.print("git: status | diff | log | branch | commit [-m ...] | push")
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
            app.run_shell(sub)
        else:
            app.run_shell("gh " + sub)
        return CommandResult()


def detect_test_command(workdir, filter_str: str) -> str:
    if (
        (workdir / "pyproject.toml").exists()
        or (workdir / "pytest.ini").exists()
        or list(workdir.glob("test_*.py"))
        or list(workdir.glob("*_test.py"))
    ):
        return f"python -m pytest {filter_str}".strip()
    if (workdir / "package.json").exists():
        return f"npm test {filter_str}".strip()
    if (workdir / "go.mod").exists():
        return f"go test ./... {filter_str}".strip()
    return ""
