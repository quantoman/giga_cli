"""Приложение Giga CLI: сборка зависимостей, интерактивный цикл и одиночная задача."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional

from .agent import Agent
from .commands import build_command_registry
from .config import Config, ConfigStore
from .constants import DEFAULT_MODEL, KNOWN_MODELS
from .hooks import HookManager
from .input_ux import ConsoleInput, InterruptWatcher, build_console_input
from .llm import GigaLLM, build_llm
from .mcp import MCPManager
from .multimodal import MultimodalSupport
from .planner import Planner
from .security import Approver, CommandPolicy, PathGuard, SecretMasker
from .session import Session
from .tools import CommandRunner, build_tool_registry
from .ui import UI
from .utils import configure_utf8_stdio


class GigaApp:
    """Корневой объект приложения: владеет конфигом, сессией, агентом и командами."""

    def __init__(
        self,
        config: Config,
        store: ConfigStore,
        workdir: Path,
        ui: Optional[UI] = None,
        llm: Optional[GigaLLM] = None,
        console_input: Optional[ConsoleInput] = None,
        reset_api_key: bool = False,
    ):
        self.config = config
        self.store = store
        self.workdir = Path(workdir).resolve()
        self.ui = ui or UI()
        self.masker = SecretMasker()
        self.ui.masker = self.masker
        self.ui.apply_theme(config.theme)
        self.ui.set_language(config.lang)
        if config.model not in KNOWN_MODELS:
            self.ui.warn(self.ui.tr("model_invalid_fallback", model=config.model, fallback=DEFAULT_MODEL))
            config.model = DEFAULT_MODEL
        self.guard = PathGuard(self.workdir, config.protected_files)
        self.policy = CommandPolicy(config)
        self.approver = Approver(config, self.ui)
        self.multimodal = MultimodalSupport(self.workdir, self.guard, self.config)
        self.session = Session(store.sessions_dir, self.guard, self.masker)
        self.hooks = HookManager(self.workdir, self.session)
        self.llm = llm or build_llm(self.ui, reset_key=reset_api_key)
        self.llm.model = config.model
        self.runner = CommandRunner(
            self.workdir, config, self.policy, self.approver, self.session, self.ui, hooks=self.hooks
        )
        self.tools = build_tool_registry(
            self.guard, config, self.session, self.approver, self.runner, hooks=self.hooks
        )
        self.mcp = MCPManager(self.workdir, self.store.config_dir, self.session)
        self._mcp_tool_names: list[str] = []
        self.reload_mcp()
        self.agent = Agent(
            self.llm, self.tools, config, self.workdir, self.session, self.ui, self.masker,
            constitution_path=self.store.constitution_file,
        )
        self.planner = Planner(self.llm, self.masker)
        self.commands = build_command_registry()
        self.console_input = console_input or build_console_input(
            self.workdir,
            self.store.config_dir / "history.txt",
            self._command_names,
            self.ui,
            prompt_ansi=self.ui.prompt_ansi,
        )

    # --- общие действия ---
    def reload_mcp(self) -> list:
        """Переподключает MCP-серверы и обновляет MCP-инструменты в реестре."""
        for name in self._mcp_tool_names:
            self.tools.unregister(name)
        adapters = self.mcp.connect_all()
        self._mcp_tool_names = []
        for adapter in adapters:
            self.tools.register(adapter)
            self._mcp_tool_names.append(adapter.name)
        return adapters

    def close(self) -> None:
        self.mcp.close_all()

    def _command_names(self) -> list[str]:
        names = list(self.commands.names())
        names.extend(f"/{name}" for name in self.config.custom_commands)
        return names

    def _ask(self, history: list, stream: bool = True) -> str:
        """Запрос к агенту с возможностью прервать Esc (Windows) / Ctrl+C."""
        with InterruptWatcher() as watcher:
            return self.agent.ask(history, cancel_event=watcher.cancelled, stream=stream)

    def _display_answer(self, ans: str, stats: str, context: str) -> None:
        """Рамка выводится один раз: потоково или здесь, если ответ не стримился."""
        if self.agent.last_answer_streamed:
            self.ui.answer_stats(stats, context=context)
        else:
            self.ui.answer(ans, stats, context=context)

    # --- общие действия ---
    def run_shell(self, command: str) -> None:
        self.ui.print(f"▶️  {command}")
        result = self.runner.run(command)
        self.ui.print(f"  {result}")

    def _make_user_message(self, text: str) -> dict:
        """Сообщение пользователя: картинки по путям в тексте прикрепляются для vision-моделей."""
        result = self.multimodal.build_user_content(text)
        for warning in result.warnings:
            self.ui.warn(f"⚠️ {warning}")
        return {"role": "user", "content": result.content}

    def _send_prompt(self, prompt: str, history: list) -> None:
        """Отправить промпт агенту (используется шаблонами и кастомными командами)."""
        history.append(self._make_user_message(prompt))
        self.session.log_transcript("user", prompt)
        ans = self._ask(history)
        history.append({"role": "assistant", "content": ans})
        stats = self.ui.tr("stats_simple", n=len(ans) // 4)
        self._display_answer(ans, stats, self._context_line(history))
        self.session.log_transcript("assistant", ans)

    def _context_line(self, history: list) -> str:
        used, limit = self.agent.context_usage(history)
        percent = min(100, round(used / limit * 100)) if limit else 0
        used_str = f"{used:,}".replace(",", " ")
        limit_str = f"{limit:,}".replace(",", " ")
        return self.ui.tr("context_line", used=used_str, limit=limit_str, percent=percent)

    def _handle_custom_command(self, name: str, history: list) -> bool:
        template = self.config.custom_commands.get(name)
        if not template:
            return False
            self.ui.print(self.ui.tr("custom_command", name=name, template=template))
        if template.startswith("/run "):
            self.run_shell(template[5:].strip())
        elif template.startswith(("git ", "python", "pytest", "npm", "go ")):
            self.run_shell(template)
        else:
            self._send_prompt(template, history)
        return True

    # --- режим одной задачи (non-interactive) ---
    def run_task(self, task: str) -> int:
        configure_utf8_stdio()
        plan_text = ""
        if self.config.plan_mode:
            plan_text = self.planner.make_plan(task)
            print(self.ui.tr("title_plan") + ":\n" + plan_text)
            if sys.stdin.isatty():
                if not self.ui.confirm(self.ui.tr("plan_prompt_task"), default=True):
                    print(self.ui.tr("cancelled_plain"))
                    return 0
            else:
                print(self.ui.tr("plan_auto_accepted"))

        history = self.agent.build_history()
        history.append(self._make_user_message((plan_text + "\n\n" if plan_text else "") + task))
        self.session.log_transcript("user", task)
        ans = self._ask(history, stream=False)
        print(ans)
        self.session.log_transcript("assistant", ans)
        return 1 if ans.startswith("❌") else 0

    def maybe_setup_constitution(self) -> None:
        """При первом интерактивном запуске предлагает настроить giga.md."""
        if self.config.constitution_prompted or self.store.constitution_file.exists():
            return
        try:
            interactive = bool(self.ui.console.is_terminal and sys.stdin and sys.stdin.isatty())
        except Exception:
            interactive = False
        if not interactive:
            return
        from .constitution import offer_constitution_setup

        offer_constitution_setup(self)
        self.config.constitution_prompted = True
        try:
            self.store.save(self.config)
        except Exception:
            pass

    # --- интерактивный цикл ---
    def run_interactive(self) -> None:
        self.ui.banner(self.config, self.workdir)
        self.maybe_setup_constitution()
        history = self.agent.build_history()

        while True:
            try:
                q = self.console_input.read().strip()
            except (EOFError, KeyboardInterrupt):
                self.ui.print("\n👋")
                break

            if not q:
                continue

            if q.startswith("/"):
                cmd, _, rest = q.partition(" ")
                cmd = cmd.lower()
                command = self.commands.get(cmd)
                if command:
                    result = command.execute(self, history, rest)
                    if result.should_exit:
                        break
                    if result.history is not None:
                        history = result.history
                    if result.prompt is not None:
                        self._send_prompt(result.prompt, history)
                    continue
                if self._handle_custom_command(cmd[1:], history):
                    continue
                self.ui.print(self.ui.tr("unknown_command", cmd=cmd))
                continue

            # обычный запрос к агенту: строка ввода остаётся вопросом, без дублирования рамкой
            self.session.turns += 1
            self.session.log_transcript("user", q)

            plan_text = ""
            if self.config.plan_mode:
                plan_text = self.planner.make_plan(q)
                self.ui.plan_panel(plan_text)
                if not self.ui.confirm(self.ui.tr("plan_prompt"), default=True):
                    self.ui.print(self.ui.tr("cancelled"))
                    continue

            history.append(self._make_user_message((plan_text + "\n\n" if plan_text else "") + q))
            ans = self._ask(history)
            history.append({"role": "assistant", "content": ans})
            stats = self.ui.tr("stats_full", n=len(ans) // 4, total=self.session.tokens_est)
            self._display_answer(ans, stats, self._context_line(history))
            self.session.log_transcript("assistant", ans)
