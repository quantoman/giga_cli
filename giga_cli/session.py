"""Сессия: идентификатор, статистика, снапшоты, откат, логи, экспорт/импорт, рабочее окно."""
from __future__ import annotations

import difflib
import json
import re
import shutil
import time
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

from .security import PathGuard, SecretMasker
from .utils import is_binary, load_ignore_patterns, is_ignored, read_text_auto


@dataclass
class ToolStep:
    """Один свёрнутый шаг агента (вызов инструмента + его результат)."""

    index: int
    name: str
    summary: str
    args: str
    result: str


class Session:
    """Состояние одной сессии работы CLI."""

    def __init__(self, sessions_dir: Path, guard: PathGuard, masker: SecretMasker):
        self.sessions_dir = Path(sessions_dir)
        self.guard = guard
        self.masker = masker
        self.workdir = guard.workdir
        self.id = uuid.uuid4().hex[:12]
        self.start = time.time()
        self.turns = 0
        self.tokens_est = 0
        self.snapshots: dict[str, tuple[Optional[str], Optional[str]]] = {}
        self.edit_stack: dict[str, list[str]] = {}
        self.context_files: list[tuple[str, str]] = []
        self.steps: list[ToolStep] = []

    # --- жизненный цикл ---
    def new(self) -> None:
        self.log_event("end", "новая сессия")
        self.id = uuid.uuid4().hex[:12]
        self.start = time.time()
        self.turns = 0
        self.tokens_est = 0
        self.snapshots.clear()
        self.edit_stack.clear()
        self.context_files.clear()
        self.steps.clear()

    def dir(self) -> Path:
        d = self.sessions_dir / self.id
        d.mkdir(parents=True, exist_ok=True)
        return d

    # --- рабочее окно ---
    def add_context(self, rel_path: str, text: str) -> None:
        self.context_files.append((rel_path, text))

    def remove_context(self, path: str) -> bool:
        target = path.strip().replace("\\", "/")
        before = len(self.context_files)
        self.context_files[:] = [(p, t) for p, t in self.context_files if p.replace("\\", "/") != target]
        return len(self.context_files) < before

    # --- шаги агента ---
    def add_step(self, name: str, args_text: str, result: str, summary: str) -> ToolStep:
        clean_result = self.masker.mask(result)
        if len(clean_result) > 12000:
            clean_result = clean_result[:12000] + "\n… (сокращено)"
        step = ToolStep(
            index=len(self.steps) + 1,
            name=name,
            summary=self.masker.mask(summary),
            args=self.masker.mask(args_text)[:4000],
            result=clean_result,
        )
        self.steps.append(step)
        return step

    # --- снапшоты и diff ---
    def take_snapshot(self, path: str, before: str) -> None:
        target = self.guard.resolve(path)
        if target is None:
            return
        diffs_dir = self.dir() / "diffs"
        diffs_dir.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%H%M%S_%f")[:-3]
        (diffs_dir / f"{stamp}_{target.name}.before.txt").write_text(before, encoding="utf-8", newline="")
        # сохраняем «до начала сессии»: повторные правки не должны перетирать оригинал
        if str(target) not in self.snapshots or self.snapshots[str(target)][0] is None:
            self.snapshots[str(target)] = (before, None)

    def save_after_snapshot(self, path: str, after: str, before_last: Optional[str] = None) -> None:
        target = self.guard.resolve(path)
        if target is None:
            return
        prev_before, _ = self.snapshots.get(str(target), (None, None))
        session_before = prev_before if prev_before is not None else (before_last or "")
        diffs_dir = self.dir() / "diffs"
        diffs_dir.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%H%M%S_%f")[:-3]
        (diffs_dir / f"{stamp}_{target.name}.after.txt").write_text(after, encoding="utf-8")
        self.snapshots[str(target)] = (session_before, after)
        if before_last is not None:
            self.edit_stack.setdefault(str(target), []).append(before_last)

    def text_diff(self, path: str) -> str:
        target = self.guard.resolve(path)
        if target is None:
            return "❌ путь вне рабочей папки"
        before, after = self.snapshots.get(str(target), (None, None))
        if not before and not after:
            return "📭 изменений по этому файлу в сессии нет"
        a = (before or "").splitlines(keepends=True)
        current = after
        if current is None:
            try:
                current = read_text_auto(target)
            except Exception:
                current = ""
        b = current.splitlines(keepends=True)
        diff = difflib.unified_diff(a, b, fromfile=f"a/{target.name}", tofile=f"b/{target.name}", n=3)
        return "".join(diff) or "✅ файлы идентичны"

    def get_before(self, target: Path) -> Optional[str]:
        return self.snapshots.get(str(target), (None, None))[0]

    def restore_state(self, target: Path, before: str) -> None:
        self.snapshots[str(target)] = (before, before)
        self.edit_stack.pop(str(target), None)

    def pop_undo(self, target: Path) -> Optional[str]:
        """Достаёт предыдущее содержимое файла (undo по шагу) и обновляет снапшот."""
        stack = self.edit_stack.get(str(target)) or []
        if not stack:
            return None
        prev = stack.pop()
        before = self.snapshots.get(str(target), (prev, None))[0]
        self.snapshots[str(target)] = (before, prev)
        return prev

    # --- логи ---
    def log_transcript(self, role: str, content: str) -> None:
        try:
            line = json.dumps(
                {"ts": time.time(), "role": role, "content": self.masker.mask(content)[:20000]},
                ensure_ascii=False,
            )
            with (self.dir() / "transcript.jsonl").open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass

    def log_command(self, command: str, rc: int, output: str) -> None:
        try:
            line = json.dumps(
                {"ts": time.time(), "cmd": self.masker.mask(command), "rc": rc, "out": self.masker.mask(output)[:4000]},
                ensure_ascii=False,
            )
            with (self.dir() / "commands.log").open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass

    def log_event(self, name: str, detail: str = "") -> None:
        try:
            line = json.dumps(
                {"ts": time.time(), "event": name, "detail": self.masker.mask(detail)},
                ensure_ascii=False,
            )
            with (self.dir() / "events.jsonl").open("a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass

    # --- экспорт / импорт ---
    def export_markdown(self, target: Path) -> int:
        lines = [
            f"# Giga CLI — сессия {self.id}\n",
            f"- начало: {datetime.fromtimestamp(self.start).isoformat()}",
            f"- рабочая папка: {self.workdir}\n",
        ]
        transcript = self.dir() / "transcript.jsonl"
        if transcript.exists():
            for line in transcript.read_text(encoding="utf-8").splitlines():
                try:
                    event = json.loads(line)
                    ts = datetime.fromtimestamp(event.get("ts", 0)).strftime("%H:%M:%S")
                    lines.append(f"## {event.get('role', '?')} @ {ts}\n\n{event.get('content', '')}\n")
                except Exception:
                    pass
        target.write_text("\n".join(lines), encoding="utf-8")
        return len(lines)

    # --- сохранённые сессии ---
    def list_saved(self) -> list[dict]:
        if not self.sessions_dir.exists():
            return []
        rows = []
        for d in sorted(
            [p for p in self.sessions_dir.iterdir() if p.is_dir()],
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )[:30]:
            transcript = d / "transcript.jsonl"
            lines = len(transcript.read_text(encoding="utf-8", errors="replace").splitlines()) if transcript.exists() else 0
            rows.append({
                "id": d.name,
                "created": datetime.fromtimestamp(d.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
                "lines": lines,
                "has_diffs": (d / "diffs").exists(),
                "current": d.name == self.id,
            })
        return rows

    def load_saved_messages(self, sid: str) -> Optional[list[dict]]:
        sid = sid.strip()
        d = self.sessions_dir / sid
        if not sid or not d.exists() or not (d / "transcript.jsonl").exists():
            return None
        messages: list[dict] = []
        for line in (d / "transcript.jsonl").read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                event = json.loads(line)
            except Exception:
                continue
            role = event.get("role")
            content = event.get("content")
            if role in ("user", "assistant") and isinstance(content, str) and content.strip():
                messages.append({"role": role, "content": content})
        return messages

    def delete_saved(self, sid: str) -> str:
        sid = sid.strip()
        if not sid:
            return "использование: /session delete <id>"
        d = (self.sessions_dir / sid).resolve()
        try:
            d.relative_to(self.sessions_dir.resolve())
        except ValueError:
            return "❌ неверный id"
        if not d.exists():
            return f"❌ сессия не найдена: {sid}"
        if sid == self.id:
            return "❌ нельзя удалить текущую сессию"
        shutil.rmtree(d, ignore_errors=True)
        return f"✅ сессия удалена: {sid}"


def parse_dialog_file(target: Path) -> list[dict]:
    """Импорт диалога из markdown (/export) или json: список сообщений user/assistant."""
    raw = read_text_auto(target)
    imported: list[dict] = []
    if target.suffix.lower() == ".json":
        data = json.loads(raw)
        if isinstance(data, dict):
            data = data.get("messages", data.get("history", []))
        for m in data if isinstance(data, list) else []:
            role, content = m.get("role"), m.get("content")
            if role in ("user", "assistant") and isinstance(content, str) and content.strip():
                imported.append({"role": role, "content": content})
        return imported

    current_role, buf = None, []
    for line in raw.splitlines():
        match = re.match(r"^##\s+(user|assistant|пользователь|ассистент)\b.*$", line, re.I)
        if match:
            if current_role and buf:
                imported.append({"role": current_role, "content": "\n".join(buf).strip()})
            current_role = "user" if match.group(1).lower() in ("user", "пользователь") else "assistant"
            buf = []
        elif current_role:
            buf.append(line)
    if current_role and buf:
        imported.append({"role": current_role, "content": "\n".join(buf).strip()})
    return [m for m in imported if m["content"]]
