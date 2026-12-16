"""Файловые инструменты: list_dir, read_file, write_file, patch_file, grep."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from .base import Tool
from ..security import PathGuard
from ..utils import is_binary, is_ignored, load_ignore_patterns, read_text_auto

if TYPE_CHECKING:
    from ..config import Config
    from ..hooks import HookManager
    from ..security import Approver
    from ..session import Session


class ListDirTool(Tool):
    name = "list_dir"
    description = "Просмотр содержимого директории (только внутри рабочей папки)"
    parameters = {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}

    def __init__(self, guard: PathGuard):
        self.guard = guard

    def run(self, path: str = ".") -> str:
        target = self.guard.resolve(path)
        if target is None:
            return "❌ путь вне рабочей папки"
        if not target.exists():
            return f"❌ путь не найден: {path}"
        items = []
        for item in sorted(target.iterdir(), key=lambda x: (not x.is_dir(), x.name)):
            icon = "📁" if item.is_dir() else "📄"
            items.append(f"{icon} {item.name}")
        return "\n".join(items) if items else "📭 пусто"


class ReadFileTool(Tool):
    name = "read_file"
    description = "Чтение файла (только внутри рабочей папки). offset/limit — строки."
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "offset": {"type": "number"},
            "limit": {"type": "number"},
        },
        "required": ["path"],
    }

    def __init__(self, guard: PathGuard):
        self.guard = guard

    def run(self, path: str, offset: int = 0, limit: int = 0) -> str:
        target = self.guard.resolve(path)
        if target is None:
            return "❌ путь вне рабочей папки"
        if not target.exists():
            return f"❌ файл не найден: {path}"
        if not target.is_file():
            return f"❌ это не файл: {path}"
        if target.suffix.lower() == ".pdf":
            from ..documents import extract_pdf_text

            return f"📄 {path} (PDF):\n\n{extract_pdf_text(target)}"
        if is_binary(target):
            return f"❌ бинарный файл: {path} ({target.stat().st_size} байт) — не читаю как текст"
        try:
            text = read_text_auto(target)
        except Exception as e:
            return f"❌ ошибка чтения: {e}"
        lines = text.splitlines()
        if offset > 0:
            lines = lines[offset:]
        if limit > 0:
            lines = lines[:limit]
        text = "\n".join(lines)
        preview = text[:6000]
        return f"📄 {path} ({len(text)} символов):\n\n{preview}" + ("\n…(обрезано)" if len(text) > 6000 else "")


class WriteFileTool(Tool):
    name = "write_file"
    description = "Создать/перезаписать файл (только внутри рабочей папки, с подтверждением)"
    parameters = {
        "type": "object",
        "properties": {"path": {"type": "string"}, "content": {"type": "string"}},
        "required": ["path", "content"],
    }

    def __init__(
        self,
        guard: PathGuard,
        config: "Config",
        session: "Session",
        approver: "Approver",
        hooks: "HookManager | None" = None,
    ):
        self.guard = guard
        self.config = config
        self.session = session
        self.approver = approver
        self.hooks = hooks

    def run(self, path: str, content: str) -> str:
        target = self.guard.resolve(path)
        if target is None:
            return "❌ отказ: запись за пределами рабочей папки запрещена (раздел 14)"
        if self.config.mode == "read-only":
            return "❌ режим read-only: запись запрещена"
        if self.guard.is_protected(path):
            return f"❌ защищённый файл {path}: правка запрещена (protected_files)"
        if self.hooks is not None:
            hook = self.hooks.run("before_edit", {"tool": "write_file", "path": path, "content": content})
            if not hook.allowed:
                return f"⛔ запрещено хуком before_edit: {hook.reason}"
        if not self.approver.confirm("write_file", f"{path} ({len(content)} симв.)"):
            return "⛔ отменено пользователем"
        try:
            before = read_text_auto(target) if target.exists() else ""
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8", newline="")
            self.session.take_snapshot(path, before)
            self.session.save_after_snapshot(path, content, before_last=before)
            self.session.log_event("write_file", path)
            message = f"✅ файл записан: {path} ({len(content)} символов)"
            if self.hooks is not None:
                after = self.hooks.run("after_edit", {"tool": "write_file", "path": path})
                if after.reason:
                    message += f"\n🔔 {after.reason}"
            return message
        except Exception as e:
            return f"❌ ошибка записи: {e}"


class PatchFileTool(Tool):
    name = "patch_file"
    description = "Точечная правка файла: заменить УНИКАЛЬНЫЙ фрагмент old на new (не перезаписывать целиком)"
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "old": {"type": "string"},
            "new": {"type": "string"},
        },
        "required": ["path", "old", "new"],
    }

    def __init__(
        self,
        guard: PathGuard,
        config: "Config",
        session: "Session",
        approver: "Approver",
        hooks: "HookManager | None" = None,
    ):
        self.guard = guard
        self.config = config
        self.session = session
        self.approver = approver
        self.hooks = hooks

    def run(self, path: str, old: str, new: str) -> str:
        target = self.guard.resolve(path)
        if target is None:
            return "❌ отказ: запись за пределами рабочей папки запрещена"
        if self.config.mode == "read-only":
            return "❌ режим read-only: правка запрещена"
        if self.guard.is_protected(path):
            return f"❌ защищённый файл {path}: правка запрещена (protected_files)"
        if not target.exists():
            return f"❌ файл не найден: {path} (сначала создай через write_file)"
        if not old:
            return "❌ пустой фрагмент old — нечего искать"
        if is_binary(target):
            return f"❌ бинарный файл: {path} — точечная правка невозможна"
        try:
            text = read_text_auto(target)
        except Exception as e:
            return f"❌ ошибка чтения: {e}"
        count = text.count(old)
        if count == 0:
            return f"❌ фрагмент не найден в {path}. Покажи точный кусок текста (с отступами)."
        if count > 1:
            return f"❌ фрагмент встречается {count} раз — не уникален. Дай более длинный контекст."
        if self.hooks is not None:
            hook = self.hooks.run(
                "before_edit",
                {"tool": "patch_file", "path": path, "old": old[:500], "new": new[:500]},
            )
            if not hook.allowed:
                return f"⛔ запрещено хуком before_edit: {hook.reason}"
        if not self.approver.confirm("patch_file", f"{path}: «{old[:60]}…» → «{new[:60]}…»"):
            return "⛔ отменено пользователем"
        text = text.replace(old, new, 1)
        try:
            before = read_text_auto(target)
            target.write_text(text, encoding="utf-8", newline="")
            self.session.take_snapshot(path, before)
            self.session.save_after_snapshot(path, text, before_last=before)
            self.session.log_event("patch_file", path)
            if self.config.format_on_edit:
                run_formatter(target)
            if self.config.lint_on_edit:
                run_linter(target)
            message = f"✅ точечная правка применена: {path}"
            if self.hooks is not None:
                after = self.hooks.run("after_edit", {"tool": "patch_file", "path": path})
                if after.reason:
                    message += f"\n🔔 {after.reason}"
            return message
        except Exception as e:
            return f"❌ ошибка записи: {e}"


class GrepTool(Tool):
    name = "grep"
    description = "Поиск по содержимому файлов проекта (регулярное выражение, с учётом .gitignore/.gigaignore)"
    parameters = {
        "type": "object",
        "properties": {
            "pattern": {"type": "string"},
            "path": {"type": "string"},
            "glob": {"type": "string"},
        },
        "required": ["pattern"],
    }

    def __init__(self, guard: PathGuard):
        self.guard = guard

    def run(self, pattern: str, path: str = ".", glob: str = "*") -> str:
        if not pattern:
            return "❌ пустой шаблон поиска"
        target = self.guard.resolve(path)
        if target is None:
            return "❌ путь вне рабочей папки"
        try:
            rx = re.compile(pattern, re.I)
        except re.error as e:
            return f"❌ неверное регулярное выражение: {e}"
        patterns = load_ignore_patterns(self.guard.workdir)
        matches: list[str] = []
        files = [target] if target.is_file() else target.rglob(glob)
        for f in files:
            if not f.is_file() or f.is_symlink():
                continue
            try:
                rel = str(f.relative_to(self.guard.workdir))
            except ValueError:
                continue
            if is_ignored(rel, patterns) or is_binary(f):
                continue
            try:
                for i, line in enumerate(read_text_auto(f).splitlines(), 1):
                    if rx.search(line):
                        matches.append(f"{rel}:{i}: {line.strip()[:200]}")
                        if len(matches) >= 100:
                            break
            except Exception:
                continue
            if len(matches) >= 100:
                break
        if not matches:
            return f"🔍 по шаблону {pattern!r} ничего не найдено"
        return "\n".join(matches) + ("\n… (показаны первые 100)" if len(matches) >= 100 else "")


def run_formatter(target: Path) -> None:
    suffix = target.suffix
    try:
        if suffix == ".py":
            subprocess.run([sys.executable, "-m", "ruff", "format", str(target)], timeout=60, capture_output=True)
        elif suffix in (".js", ".ts", ".json", ".md", ".css", ".html"):
            subprocess.run(["npx", "prettier", "--write", str(target)], timeout=90, capture_output=True)
    except Exception:
        pass


def run_linter(target: Path) -> None:
    suffix = target.suffix
    try:
        if suffix == ".py":
            subprocess.run([sys.executable, "-m", "ruff", "check", "--fix", str(target)], timeout=90, capture_output=True)
        elif suffix in (".js", ".ts"):
            subprocess.run(["npx", "eslint", "--fix", str(target)], timeout=90, capture_output=True)
    except Exception:
        pass
