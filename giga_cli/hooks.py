"""Hooks (.giga/hooks): скрипты на события, JSON на stdin → JSON-решение на stdout."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:  # pragma: no cover
    from .session import Session

EVENTS = ("before_edit", "after_edit", "before_command", "after_command", "on_error")


@dataclass
class HookResult:
    """Итог хуков события: разрешено ли действие и пояснение."""

    allowed: bool = True
    reason: str = ""


class HookManager:
    """Ищет и выполняет хуки из <workdir>/.giga/hooks/ по имени события."""

    def __init__(self, workdir: Path, session: Optional["Session"] = None, timeout: float = 10.0):
        self.workdir = Path(workdir)
        self.hooks_dir = self.workdir / ".giga" / "hooks"
        self.session = session
        self.timeout = timeout

    def scripts_for(self, event: str) -> list[Path]:
        if not self.hooks_dir.is_dir():
            return []
        result: list[Path] = []
        for path in sorted(self.hooks_dir.iterdir()):
            if not path.is_file():
                continue
            stem = path.stem.lower()
            if stem == event or stem.startswith(event + "_") or stem.startswith(event + "."):
                result.append(path)
        return result

    def run(self, event: str, payload: dict) -> HookResult:
        combined = HookResult()
        for script in self.scripts_for(event):
            result = self._run_script(event, script, payload)
            if not result.allowed:
                return result
            if result.reason:
                combined.reason = f"{combined.reason}; {result.reason}" if combined.reason else result.reason
        return combined

    def _run_script(self, event: str, script: Path, payload: dict) -> HookResult:
        command = self._command_for(script)
        data = json.dumps(
            {"event": event, "workdir": str(self.workdir), **payload},
            ensure_ascii=False,
            default=str,
        )
        try:
            proc = subprocess.run(
                command,
                input=data,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout,
                cwd=str(self.workdir),
            )
        except subprocess.TimeoutExpired:
            return self._warn(event, script, "таймаут")
        except Exception as e:
            return self._warn(event, script, str(e))

        decision = self._parse_decision(proc.stdout)
        if decision is None:
            decision = {"allowed": True, "reason": ""}
        allowed = decision["allowed"]
        reason = decision["reason"] or (f"хук {script.name} запретил действие" if not allowed else "")
        if proc.returncode != 0 and allowed and not reason:
            self._log(f"{event}: {script.name} завершился с кодом {proc.returncode}")
        self._log(f"{event}: {script.name} {'deny' if not allowed else 'allow'}" + (f" ({reason})" if reason else ""))
        return HookResult(allowed=allowed, reason=reason)

    @staticmethod
    def _parse_decision(stdout: str) -> Optional[dict]:
        line = next((ln.strip() for ln in reversed(stdout.splitlines()) if ln.strip()), "")
        if not line:
            return {"allowed": True, "reason": ""}
        try:
            data = json.loads(line)
        except Exception:
            return None
        if not isinstance(data, dict):
            return {"allowed": True, "reason": ""}
        allowed = True
        if "allow" in data:
            allowed = bool(data["allow"])
        decision = data.get("decision") or data.get("action")
        if isinstance(decision, str):
            value = decision.strip().lower()
            if value in ("deny", "block", "blocked", "reject", "запретить"):
                allowed = False
            elif value in ("allow", "approve", "ok", "разрешить"):
                allowed = True
        reason = data.get("reason") or data.get("message") or ""
        return {"allowed": allowed, "reason": str(reason)}

    @staticmethod
    def _command_for(script: Path) -> list[str]:
        suffix = script.suffix.lower()
        if suffix == ".py":
            return [sys.executable, str(script)]
        if suffix == ".ps1":
            return [
                shutil.which("pwsh") or "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script),
            ]
        if suffix in (".sh", ".bash"):
            return [shutil.which("bash") or "bash", str(script)]
        if os.name == "nt" and suffix in (".bat", ".cmd"):
            return ["cmd", "/c", str(script)]
        return [str(script)]

    def _warn(self, event: str, script: Path, error: str) -> HookResult:
        self._log(f"{event}: {script.name} ошибка: {error}")
        return HookResult(allowed=True, reason=f"⚠️ хук {script.name}: {error}")

    def _log(self, message: str) -> None:
        if self.session is not None:
            try:
                self.session.log_event("hook", message)
            except Exception:
                pass
