"""Shell-инструмент: потоковое выполнение команд, фоновые задачи, таймауты."""
from __future__ import annotations

import subprocess
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from .base import Tool

if TYPE_CHECKING:
    from ..config import Config
    from ..hooks import HookManager
    from ..security import Approver, CommandPolicy
    from ..session import Session
    from ..ui import UI


class CommandRunner:
    """Исполнение shell-команд с проверкой прав, подтверждением, таймаутом и фоновыми job."""

    def __init__(
        self,
        workdir: Path,
        config: "Config",
        policy: "CommandPolicy",
        approver: "Approver",
        session: "Session",
        ui: "UI",
        hooks: "HookManager | None" = None,
    ):
        self.workdir = Path(workdir)
        self.config = config
        self.policy = policy
        self.approver = approver
        self.session = session
        self.ui = ui
        self.hooks = hooks
        self.jobs: dict[int, subprocess.Popen] = {}
        self._counter = 0

    def run(self, command: str, timeout: int = 0) -> str:
        command = command.strip()
        if not command:
            return "❌ пустая команда"

        denied, reason = self.policy.denied_reason(command)
        if denied:
            return f"❌ запрещено всегда: {reason}"

        level = self.policy.level(command)
        if level == "deny":
            return "❌ запрещено правилами permissions (deny)"
        if self.config.mode == "read-only" and level != "allow":
            return "❌ read-only: команды кроме allow-списка запрещены"
        if self.hooks is not None:
            hook = self.hooks.run("before_command", {"command": command})
            if not hook.allowed:
                return f"⛔ запрещено хуком before_command: {hook.reason}"
        if level == "ask" and not self.approver.confirm("run_command", command):
            return "⛔ отменено пользователем"

        timeout = timeout or self.config.timeout_command_sec

        if command.endswith("&"):
            return self._run_background(command[:-1].strip())

        try:
            proc = subprocess.Popen(
                command,
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                cwd=str(self.workdir),
                text=True,
                bufsize=1,
            )
            lines: list[str] = []

            def reader() -> None:
                for line in proc.stdout:
                    lines.append(line)
                    self.ui.console.print(f"  │ {line.rstrip()}", highlight=False)

            thread = threading.Thread(target=reader, daemon=True)
            thread.start()
            thread.join(timeout)
            if thread.is_alive():
                proc.kill()
                thread.join(1)
                if proc.stdout:
                    proc.stdout.close()
                self.session.log_command(command, -1, "таймаут")
                if self.hooks is not None:
                    self.hooks.run("on_error", {"tool": "run_command", "command": command, "error": "таймаут"})
                return f"⏱ таймаут: команда выполнялась дольше {timeout}с (прервано)"
            rc = proc.wait()
            if proc.stdout:
                proc.stdout.close()
            out = "".join(lines)
            self.session.log_command(command, rc, out)
            if self.hooks is not None:
                self.hooks.run("after_command", {"command": command, "rc": rc, "output": out[:4000]})
                if rc != 0:
                    self.hooks.run(
                        "on_error",
                        {"tool": "run_command", "command": command, "rc": rc, "output": out[:2000]},
                    )
            result = []
            if out:
                result.append(f"📤 вывод ({len(out)} симв., первые 2000 показаны выше)")
            result.append(f"🔚 exit code: {rc}")
            return "\n".join(result) if result else f"🔚 exit code: {rc} (вывода нет)"
        except Exception as e:
            if self.hooks is not None:
                self.hooks.run("on_error", {"tool": "run_command", "command": command, "error": str(e)})
            return f"❌ ошибка: {e}"

    def _run_background(self, cmd: str) -> str:
        if not cmd:
            return "❌ пустая команда"
        try:
            proc = subprocess.Popen(
                cmd,
                shell=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                cwd=str(self.workdir),
            )
            self._counter += 1
            self.jobs[self._counter] = proc
            self.session.log_command(cmd, -1, "фоновый запуск")
            return f"▶️  запущено в фоне [job {self._counter}]: {cmd}"
        except Exception as e:
            return f"❌ ошибка запуска: {e}"

    def jobs_report(self) -> str:
        if not self.jobs:
            return "📭 фоновых задач нет"
        lines = []
        for jid, proc in self.jobs.items():
            state = "жив" if proc.poll() is None else f"завершился, rc={proc.returncode}"
            lines.append(f"[job {jid}] pid={proc.pid} {state}")
        return "\n".join(lines)

    def kill(self, arg: str) -> str:
        try:
            jid = int(arg.strip())
        except ValueError:
            return "укажи номер: /kill 1"
        proc = self.jobs.get(jid)
        if not proc:
            return "❌ нет такого job"
        proc.kill()
        return f"✅ job {jid} убит"


class RunCommandTool(Tool):
    name = "run_command"
    description = "Выполнить команду в терминале (в рабочей папке, с таймаутом). & в конце — фон."
    parameters = {
        "type": "object",
        "properties": {"command": {"type": "string"}, "timeout": {"type": "number"}},
        "required": ["command"],
    }

    def __init__(self, runner: CommandRunner):
        self.runner = runner

    def run(self, command: str, timeout: int = 0) -> str:
        return self.runner.run(command, timeout)
