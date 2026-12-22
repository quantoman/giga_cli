"""Проектный слой: правила .giga/rules, шаблоны промптов .giga/prompts, шаблон коммита."""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from .utils import read_text_auto


class RulesLoader:
    """Читает инструкции проекта: GIGA.md/AGENTS.md и .giga/rules/*.md."""

    MAX_CHARS = 6000

    def __init__(self, workdir: Path):
        self.workdir = Path(workdir)

    def instruction_files(self) -> list[Path]:
        files: list[Path] = []
        for name in ("GIGA.md", "AGENTS.md"):
            f = self.workdir / name
            if f.exists() and f.is_file():
                files.append(f)
                break
        rules_dir = self.workdir / ".giga" / "rules"
        if rules_dir.is_dir():
            files.extend(sorted(p for p in rules_dir.glob("*.md") if p.is_file()))
        return files

    def load(self, limit: int = MAX_CHARS) -> str:
        parts: list[str] = []
        total = 0
        for f in self.instruction_files():
            try:
                text = read_text_auto(f).strip()
            except Exception:
                continue
            if not text:
                continue
            name = f.name if f.parent == self.workdir else f".giga/rules/{f.name}"
            block = f"--- {name} ---\n{text}"
            remaining = limit - total
            if remaining <= 0:
                break
            block = block[:remaining]
            parts.append(block)
            total += len(block)
        return "\n\n".join(parts)


class UserConstitution:
    """Глобальная конституция пользователя ~/.giga_cli/giga.md."""

    MAX_CHARS = 8000

    def __init__(self, path: Path):
        self.path = Path(path)

    def exists(self) -> bool:
        return self.path.is_file()

    def load(self, limit: int = MAX_CHARS) -> str:
        if not self.exists():
            return ""
        try:
            text = read_text_auto(self.path).strip()
        except Exception:
            return ""
        return text[:limit]

    def save(self, text: str) -> Path:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(text.rstrip() + "\n", encoding="utf-8")
        return self.path


class PromptTemplates:
    """Шаблоны задач из .giga/prompts/*.md."""

    def __init__(self, workdir: Path):
        self.dir = Path(workdir) / ".giga" / "prompts"

    def names(self) -> list[str]:
        if not self.dir.is_dir():
            return []
        return sorted(p.stem for p in self.dir.glob("*.md") if p.is_file())

    def get(self, name: str) -> Optional[str]:
        name = name.strip()
        if not name or "/" in name or "\\" in name or ".." in name:
            return None
        target = self.dir / f"{name}.md"
        if not target.exists() or not target.is_file():
            return None
        try:
            return read_text_auto(target).strip()
        except Exception:
            return None


class CommitTemplate:
    """Шаблон сообщения коммита из .giga/commit_template.txt."""

    def __init__(self, workdir: Path):
        self.workdir = Path(workdir)

    def load(self, session_id: str) -> str:
        path = self.workdir / ".giga" / "commit_template.txt"
        template = ""
        if path.exists() and path.is_file():
            try:
                lines = [
                    line.strip()
                    for line in read_text_auto(path).splitlines()
                    if line.strip() and not line.strip().startswith("#")
                ]
                template = " ".join(lines)
            except Exception:
                template = ""
        if not template:
            template = "giga: правки сессии {session_id}"
        return template.replace("{session_id}", session_id) or f"giga: правки сессии {session_id}"
