"""Общие утилиты: кодировки, бинарные файлы, ignore-правила, поиск в PATH."""
from __future__ import annotations

import fnmatch
import shutil
import sys
from pathlib import Path
from typing import Optional

from .constants import IGNORE_DEFAULTS


def configure_utf8_stdio(streams=None) -> None:
    """Переводит stdout/stderr в UTF-8, чтобы русский текст не падал в cp1252-пайпах."""
    for stream in (sys.stdout, sys.stderr) if streams is None else streams:
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None:
            continue
        try:
            reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, OSError, ValueError):
            pass


def read_text_auto(target: Path) -> str:
    """Чтение с авто-определением кодировки: UTF-16 (BOM) / UTF-8 / Windows-1251."""
    data = target.read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return data.decode("utf-16")
        except (UnicodeDecodeError, UnicodeError):
            pass
    try:
        return data.decode("utf-8-sig")
    except (UnicodeDecodeError, UnicodeError):
        pass
    try:
        return data.decode("cp1251")
    except (UnicodeDecodeError, UnicodeError):
        return data.decode("utf-8", errors="replace")


def is_binary(target: Path) -> bool:
    try:
        with open(target, "rb") as f:
            chunk = f.read(4096)
        return b"\x00" in chunk
    except Exception:
        return False


def load_ignore_patterns(workdir: Path) -> list[str]:
    pats: list[str] = []
    for name in (".gigaignore", ".gitignore"):
        f = Path(workdir) / name
        if f.exists():
            try:
                for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
                    line = line.strip()
                    if line and not line.startswith("#") and not line.startswith("!"):
                        pats.append(line.rstrip("/"))
            except Exception:
                pass
    return pats


def is_ignored(rel_path: str, patterns: list[str]) -> bool:
    normalized = rel_path.replace("\\", "/")
    parts = normalized.split("/")
    if any(p in IGNORE_DEFAULTS for p in parts):
        return True
    for pat in patterns:
        if fnmatch.fnmatch(normalized, pat) or fnmatch.fnmatch(parts[-1], pat):
            return True
        if any(fnmatch.fnmatch(p, pat) for p in parts):
            return True
    return False


def which(name: str) -> Optional[str]:
    return shutil.which(name)


def estimate_messages_tokens(messages: list) -> int:
    """Грубая оценка токенов контекста: ~4 символа на токен + накладные расходы."""
    total_chars = 0
    for message in messages or []:
        if not isinstance(message, dict):
            continue
        total_chars += 8
        content = message.get("content")
        if isinstance(content, str):
            total_chars += len(content)
        elif isinstance(content, list):
            for part in content:
                if not isinstance(part, dict):
                    continue
                if part.get("type") == "text":
                    total_chars += len(str(part.get("text", "")))
                elif part.get("type") == "image_url":
                    total_chars += 4000  # ~1000 токенов на изображение
        for tool_call in message.get("tool_calls") or []:
            if isinstance(tool_call, dict):
                fn = tool_call.get("function") or {}
                total_chars += len(str(fn.get("name", ""))) + len(str(fn.get("arguments", "")))
    return max(1, total_chars // 4)
