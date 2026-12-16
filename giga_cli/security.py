"""Безопасность: маскирование секретов, ограничение путей, политика команд, подтверждения."""
from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path
from typing import Optional, TYPE_CHECKING

from .constants import COMMAND_BLACKLIST, SECRET_ENV_NAMES

if TYPE_CHECKING:  # pragma: no cover
    from .config import Config
    from .ui import UI

BLACKLIST_RE = tuple(re.compile(p, re.I) for p in COMMAND_BLACKLIST)


class SecretMasker:
    """Заменяет значения секретов из окружения на *** в любом тексте."""

    def __init__(self, env_names: tuple[str, ...] = SECRET_ENV_NAMES):
        self.env_names = env_names

    def mask(self, text: str) -> str:
        if not text:
            return text
        for name in self.env_names:
            val = os.environ.get(name) or ""
            if val and len(val) > 4:
                text = text.replace(val, "***")
        return text


class PathGuard:
    """Разрешает пути только внутри рабочей папки и защищает protected_files."""

    def __init__(self, workdir: Path, protected_files: list[str]):
        self.workdir = Path(workdir).resolve()
        self.protected_files = list(protected_files)

    def resolve(self, path: str) -> Optional[Path]:
        """Возвращает Path внутри workdir или None, если путь пытается выйти наружу."""
        try:
            target = (self.workdir / path).resolve()
            target.relative_to(self.workdir)
            return target
        except (ValueError, OSError):
            return None

    def is_allowed(self, path: str) -> bool:
        return self.resolve(path) is not None

    def is_protected(self, path: str) -> bool:
        rel = path.replace("\\", "/")
        while rel.startswith("./"):
            rel = rel[2:]
        rel = rel.lstrip("/")
        for pat in self.protected_files:
            p = pat.replace("\\", "/").strip("/")
            if not p:
                continue
            if fnmatch.fnmatch(rel, p) or rel == p or rel.startswith(p + "/"):
                return True
            if fnmatch.fnmatch(Path(rel).name, p):
                return True
        return False


class CommandPolicy:
    """Уровни прав на команды: allow / ask / deny + жёсткий чёрный список."""

    def __init__(self, config: "Config"):
        self.config = config

    def denied_reason(self, command: str) -> tuple[bool, str]:
        for rx in BLACKLIST_RE:
            if rx.search(command):
                return True, f"команда в чёрном списке ({rx.pattern})"
        return False, ""

    def level(self, command: str) -> str:
        if self.denied_reason(command)[0]:
            return "deny"
        for pat in self.config.perm_deny:
            if self.matches(command, pat):
                return "deny"
        for pat in self.config.perm_allow:
            if self.matches(command, pat):
                return "allow"
        return "ask"

    @staticmethod
    def matches(command: str, pattern: str) -> bool:
        cmd, pat = command.strip(), pattern.strip()
        if not pat:
            return False
        if cmd == pat:
            return True
        # префикс — только по границе слова/разделителя команд
        if cmd.startswith(pat) and len(cmd) > len(pat) and cmd[len(pat)] in (" ", "\t", ";", "&", "|", ">", "<"):
            return True
        try:
            return fnmatch.fnmatch(cmd, pat)
        except Exception:
            return False


class Approver:
    """Подтверждение действий с учётом режима (ask / full-auto / read-only)."""

    def __init__(self, config: "Config", ui: "UI"):
        self.config = config
        self.ui = ui

    def confirm(self, kind: str, detail: str) -> bool:
        if self.config.mode == "full-auto":
            return True
        if self.config.mode == "read-only":
            self.ui.error(self.ui.tr("readonly_forbidden", kind=kind))
            return False
        prompt = "  ⚠️  " + self.ui.tr("confirm_action", kind=kind, detail=detail)
        return self.ui.confirm(
            prompt,
            default=False,
            yes_label=self.ui.tr("confirm_allow_kind", kind=kind),
            no_label=self.ui.tr("confirm_deny"),
        )
