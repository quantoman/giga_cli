"""Команды рабочего контекста и diff/откатов: /add, /rm, /context, /grep, /diff, /revert, /restore."""
from __future__ import annotations

from pathlib import Path

from .base import Command, CommandResult
from ..utils import is_binary, is_ignored, load_ignore_patterns, read_text_auto


class AddCommand(Command):
    name = "/add"

    def execute(self, app, history, args):
        path = args.strip()
        ui = app.ui
        if not path:
            ui.print("укажи путь: /add <файл|папка|.>")
            return CommandResult()
        target = app.guard.resolve(path)
        if target is None:
            ui.print("❌ путь вне рабочей папки")
            return CommandResult()
        if not target.exists():
            ui.print("❌ путь не найден")
            return CommandResult()
        if target.is_dir():
            patterns = load_ignore_patterns(app.workdir)
            existing = {p for p, _ in app.session.context_files}
            added, total_chars = 0, 0
            for f in sorted(target.rglob("*")):
                if not f.is_file() or f.is_symlink() or is_binary(f):
                    continue
                try:
                    rel = str(f.relative_to(app.workdir))
                except ValueError:
                    continue
                if is_ignored(rel, patterns) or rel in existing or app.guard.is_protected(rel):
                    continue
                if total_chars > 200000 or added >= 50:
                    break
                try:
                    text = read_text_auto(f)
                except Exception:
                    continue
                app.session.add_context(rel, text[:3000])
                added += 1
                total_chars += len(text)
            app.session.log_event("add", f"{path} ({added} файлов)")
            ui.print(f"✅ в контексте файлов: {added} (~{total_chars} симв.)")
            return CommandResult()
        if app.guard.is_protected(path):
            ui.print(f"❌ защищённый файл {path}: добавление в контекст запрещено")
            return CommandResult()
        try:
            text = read_text_auto(target)
        except Exception as e:
            ui.print(f"❌ {e}")
            return CommandResult()
        rel = str(target.relative_to(app.workdir))
        app.session.add_context(rel, text)
        app.session.log_event("add", path)
        ui.print(f"✅ в контексте: {rel} ({len(text)} симв.)")
        return CommandResult()


class RmCommand(Command):
    name = "/rm"

    def execute(self, app, history, args):
        path = args.strip().replace("\\", "/")
        if not path:
            app.ui.print("укажи путь: /rm <файл>")
            return CommandResult()
        if app.session.remove_context(path):
            app.session.log_event("rm_context", path)
            app.ui.print(f"✅ убрано из контекста: {path}")
        else:
            app.ui.print(f"❌ {path} нет в рабочем контексте")
        return CommandResult()


class ContextCommand(Command):
    name = "/context"

    def execute(self, app, history, args):
        if not app.session.context_files:
            app.ui.print("📭 рабочий контекст пуст (/add <файл>)")
            return CommandResult()
        rows = [(p, f"{len(preview)} симв.") for p, preview in app.session.context_files]
        app.ui.console.print(app.ui.table("Рабочий контекст", ["Файл", "Размер"], rows))
        return CommandResult()


class GrepCommand(Command):
    name = "/grep"

    def execute(self, app, history, args):
        parts = args.strip().split(None, 1)
        if not parts:
            app.ui.print("использование: /grep <шаблон> [путь]")
            return CommandResult()
        pattern = parts[0]
        path = parts[1] if len(parts) > 1 else "."
        tool = app.tools.get("grep")
        app.ui.print(tool.run(pattern=pattern, path=path) if tool else "❌ инструмент grep недоступен")
        return CommandResult()


class DiffCommand(Command):
    name = "/diff"

    def execute(self, app, history, args):
        ui = app.ui
        if args.strip():
            ui.print(f"[bold]diff {args.strip()}[/]\n" + app.session.text_diff(args.strip()))
            return CommandResult()
        if not app.session.snapshots:
            ui.print("📭 изменений в сессии нет")
            return CommandResult()
        for path in app.session.snapshots:
            ui.print(f"[bold]diff {path}[/]\n" + app.session.text_diff(path) + "\n")
        return CommandResult()


class RevertCommand(Command):
    name = "/revert"

    def execute(self, app, history, args):
        ui = app.ui
        path = args.strip()
        if not path:
            if len(app.session.snapshots) == 1:
                path = next(iter(app.session.snapshots))
            else:
                names = ", ".join(Path(p).name for p in app.session.snapshots) or "нет правок"
                ui.print(f"укажи файл: /revert <файл>  (в сессии: {names})")
                return CommandResult()
        target = app.guard.resolve(path)
        if target is None:
            ui.print("❌ путь вне рабочей папки")
            return CommandResult()
        prev = app.session.pop_undo(target)
        if prev is None:
            ui.print(f"📭 по {path} нет правок для отката")
            return CommandResult()
        target.write_text(prev, encoding="utf-8", newline="")
        app.session.log_event("revert", path)
        ui.print(f"✅ откачена последняя правка: {path}")
        return CommandResult()


class RestoreCommand(Command):
    name = "/restore"

    def execute(self, app, history, args):
        ui = app.ui
        target = app.guard.resolve(args.strip())
        if target is None:
            ui.print("❌ путь вне рабочей папки")
            return CommandResult()
        before = app.session.get_before(target)
        if before is None:
            ui.print("📭 снапшота «до» нет — нечего восстанавливать")
            return CommandResult()
        if not ui.confirm(f"  ⚠️  восстановить {args.strip()} к состоянию на начало сессии?", default=False):
            return CommandResult()
        target.write_text(before, encoding="utf-8", newline="")
        app.session.restore_state(target, before)
        app.session.log_event("restore", args.strip())
        ui.print("✅ восстановлено")
        return CommandResult()
