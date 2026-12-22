"""Smoke-тесты пакета giga_cli (unittest, без сети)."""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import threading
import unittest
import unittest.mock
from pathlib import Path
from types import SimpleNamespace

from rich.console import Console

from giga_cli.app import GigaApp
from giga_cli.commands import build_command_registry
from giga_cli.config import Config, ConfigStore
from giga_cli.input_ux import (
    HAS_PROMPT_TOOLKIT,
    GigaCompleter,
    InterruptWatcher,
    PlainConsoleInput,
    build_console_input,
)
from giga_cli.llm import GigaLLM
from giga_cli.security import Approver, CommandPolicy, PathGuard, SecretMasker
from giga_cli.ui import UI
from giga_cli.utils import is_binary, read_text_auto


class FakeStream:
    def __init__(self, chunks):
        self.chunks = chunks

    def __iter__(self):
        return iter(self.chunks)


class FakeCompletions:
    def __init__(self, responses=None, text="ok"):
        self.responses = list(responses or [])
        self.text = text
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if kwargs.get("stream"):
            return FakeStream(self.responses.pop(0))
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=self.text))])


class FakeClient:
    def __init__(self, responses=None, text="ok"):
        self.chat = SimpleNamespace(completions=FakeCompletions(responses, text))


def chunk_tool_call(idx, call_id, name, args):
    return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(
        content=None,
        tool_calls=[SimpleNamespace(index=idx, id=call_id, function=SimpleNamespace(name=name, arguments=args))],
    ))])


def chunk_content(text):
    return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=text, tool_calls=None))])


class BaseCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="giga_pkg_test_")
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def make_app(self, mode="full-auto", responses=None, text="ok", console_input=None):
        store = ConfigStore(self.tmp / ".giga")
        config = store.load()
        config.mode = mode
        config.format_on_edit = False
        config.lint_on_edit = False
        ui = UI(
            console=Console(file=io.StringIO(), force_terminal=False, color_system=None, width=140),
            masker=SecretMasker(),
        )
        llm = GigaLLM(FakeClient(responses, text), config.model)
        return GigaApp(
            config=config, store=store, workdir=self.tmp, ui=ui, llm=llm, console_input=console_input
        )


class TestConfigAndSecurity(BaseCase):
    def test_config_roundtrip(self):
        store = ConfigStore(self.tmp / ".giga")
        cfg = store.load()
        self.assertEqual(cfg.mode, "ask")
        self.assertEqual(cfg.lang, "ru")
        self.assertIn(".env", cfg.protected_files)
        cfg.model = "GigaChat/GigaChat-2"
        cfg.mode = "full-auto"
        cfg.custom_commands = {"deploy": "echo hi"}
        store.save(cfg)

        reloaded = store.load()
        self.assertEqual(reloaded.model, "GigaChat/GigaChat-2")
        self.assertEqual(reloaded.mode, "full-auto")
        self.assertEqual(reloaded.custom_commands, {"deploy": "echo hi"})
        self.assertTrue(store.config_file.exists())

    def test_path_guard(self):
        guard = PathGuard(self.tmp, [".env", "LICENSE", "migrations/"])
        self.assertIsNotNone(guard.resolve("a.txt"))
        self.assertIsNone(guard.resolve("../outside.txt"))
        self.assertTrue(guard.is_protected(".env"))
        self.assertTrue(guard.is_protected("LICENSE"))
        self.assertTrue(guard.is_protected("migrations/0001.py"))
        self.assertFalse(guard.is_protected("main.py"))

    def test_command_policy(self):
        cfg = Config(mode="ask")
        policy = CommandPolicy(cfg)
        self.assertEqual(policy.level("ls"), "allow")
        self.assertEqual(policy.level("ls -la"), "allow")
        self.assertEqual(policy.level("lsof"), "ask")
        self.assertEqual(policy.level("rm -rf /"), "deny")
        self.assertEqual(policy.level("rd /s /q C:\\"), "deny")
        self.assertEqual(policy.level("del /f /q x.txt"), "deny")
        self.assertEqual(policy.level("pip install x"), "ask")
        self.assertEqual(policy.level("git status"), "allow")

    def test_secret_masker(self):
        os.environ["GIGACHAT_API_KEY"] = "super-secret-key-123"
        try:
            masker = SecretMasker()
            self.assertNotIn("super-secret-key-123", masker.mask("ключ: super-secret-key-123"))
            self.assertIn("***", masker.mask("ключ: super-secret-key-123"))
        finally:
            del os.environ["GIGACHAT_API_KEY"]

    def test_read_text_auto_and_binary(self):
        (self.tmp / "cp1251.txt").write_bytes("Привет, мир!".encode("cp1251"))
        self.assertEqual(read_text_auto(self.tmp / "cp1251.txt"), "Привет, мир!")
        (self.tmp / "u16.txt").write_bytes("Привет".encode("utf-16"))
        self.assertEqual(read_text_auto(self.tmp / "u16.txt"), "Привет")
        (self.tmp / "bin.dat").write_bytes(b"\x00\x01\x02")
        self.assertTrue(is_binary(self.tmp / "bin.dat"))


class TestToolsAndCommands(BaseCase):
    def test_file_tools_and_undo(self):
        app = self.make_app()
        tools = app.tools
        masker = app.masker

        r = tools.execute("write_file", {"path": "sub/a.txt", "content": "hello\nworld\n"}, masker)
        self.assertTrue(r.startswith("✅"), r)
        r = tools.execute("patch_file", {"path": "sub/a.txt", "old": "world", "new": "giga"}, masker)
        self.assertTrue(r.startswith("✅"), r)
        self.assertEqual((self.tmp / "sub" / "a.txt").read_bytes(), "hello\ngiga\n".encode("utf-8"))

        r = tools.execute("read_file", {"path": "sub/a.txt"}, masker)
        self.assertIn("hello", r)
        r = tools.execute("list_dir", {"path": "sub"}, masker)
        self.assertIn("a.txt", r)

        # protected files
        r = tools.execute("write_file", {"path": ".env", "content": "X=1"}, masker)
        self.assertIn("запрещена", r)
        r = tools.execute("write_file", {"path": "LICENSE", "content": "x"}, masker)
        self.assertIn("запрещена", r)

        # diff until changes exist
        diff = app.session.text_diff("sub/a.txt")
        self.assertIn("hello", diff)

        # revert last edit then restore to session start
        app.commands.get("/revert").execute(app, [], "sub/a.txt")
        self.assertEqual((self.tmp / "sub" / "a.txt").read_text(encoding="utf-8"), "hello\nworld\n")
        app.commands.get("/revert").execute(app, [], "sub/a.txt")
        self.assertEqual((self.tmp / "sub" / "a.txt").read_text(encoding="utf-8"), "")
        app.ui.confirm = lambda *a, **k: True
        app.commands.get("/restore").execute(app, [], "sub/a.txt")
        self.assertEqual((self.tmp / "sub" / "a.txt").read_text(encoding="utf-8"), "")

    def test_read_only_mode(self):
        app = self.make_app(mode="read-only")
        r = app.tools.execute("write_file", {"path": "x.txt", "content": "1"}, app.masker)
        self.assertIn("read-only", r)
        r = app.runner.run("ls")
        self.assertNotIn("запрещено", r)

    def test_grep_and_ignore(self):
        app = self.make_app()
        (self.tmp / ".gigaignore").write_text("ignored/\n", encoding="utf-8")
        (self.tmp / "ignored").mkdir()
        (self.tmp / "ignored" / "x.py").write_text("needle = 1\n", encoding="utf-8")
        (self.tmp / "code.py").write_text("needle = 2\nother = 3\n", encoding="utf-8")
        result = app.tools.execute("grep", {"pattern": "needle"}, app.masker)
        self.assertIn("code.py", result)
        self.assertNotIn("ignored", result)

        app.commands.get("/add").execute(app, [], ".")
        files = [p for p, _ in app.session.context_files]
        self.assertIn("code.py", files)
        self.assertFalse(any("ignored" in p for p in files))
        self.assertFalse(any(p.endswith(".env") for p in files))

        app.commands.get("/rm").execute(app, [], "code.py")
        self.assertNotIn("code.py", [p for p, _ in app.session.context_files])
        app.commands.get("/context").execute(app, [], "")

    def test_agent_tool_calls(self):
        fake = FakeClient([
            [
                chunk_tool_call(0, "call_a", "list_dir", json.dumps({"path": "."})),
                chunk_tool_call(1, "call_b", "write_file", json.dumps({"path": "out.txt", "content": "hi"})),
            ],
            [chunk_content("Готово")],
        ])
        app = self.make_app()
        app.llm = GigaLLM(fake, "test-model")
        app.agent.llm = app.llm

        history = app.agent.build_history()
        history.append({"role": "user", "content": "посмотри"})
        ans = app.agent.ask(history)
        self.assertEqual(ans, "Готово")
        assistant_msgs = [m for m in history if m.get("role") == "assistant"]
        tool_msgs = [m for m in history if m.get("role") == "tool"]
        self.assertEqual(len(assistant_msgs), 1)
        self.assertEqual([tc["id"] for tc in assistant_msgs[0]["tool_calls"]], ["call_a", "call_b"])
        self.assertEqual([m["tool_call_id"] for m in tool_msgs], ["call_a", "call_b"])
        self.assertTrue((self.tmp / "out.txt").exists())
        self.assertEqual(len(fake.chat.completions.calls), 2)

    def test_tool_steps_collapsed_and_expandable(self):
        (self.tmp / "secret.txt").write_text("UNIQUE_FILE_CONTENT_123\n", encoding="utf-8")
        fake = FakeClient([
            [chunk_tool_call(0, "call_a", "read_file", json.dumps({"path": "secret.txt"}))],
            [chunk_content("Готово")],
        ])
        app = self.make_app()
        app.llm = GigaLLM(fake, "test-model")
        app.agent.llm = app.llm
        history = app.agent.build_history()
        history.append({"role": "user", "content": "посмотри"})

        ans = app.agent.ask(history)
        self.assertEqual(ans, "Готово")
        self.assertEqual(len(app.session.steps), 1)
        step = app.session.steps[0]
        self.assertEqual(step.name, "read_file")
        self.assertIn("read_file secret.txt", step.summary)

        out = app.ui.console.file.getvalue()
        self.assertIn("1. 🔧 read_file secret.txt", out)
        self.assertNotIn("UNIQUE_FILE_CONTENT_123", out)

        # /steps без аргументов вне TTY печатает свёрнутый список
        app.commands.get("/steps").execute(app, history, "")
        out = app.ui.console.file.getvalue()
        self.assertIn("/steps — открыть список шагов", out)
        self.assertNotIn("UNIQUE_FILE_CONTENT_123", out)

        # /steps N раскрывает подробности шага
        app.commands.get("/steps").execute(app, history, "1")
        out = app.ui.console.file.getvalue()
        self.assertIn("UNIQUE_FILE_CONTENT_123", out)
        self.assertIn("Аргументы:", out)
        self.assertIn("Результат:", out)

        app.commands.get("/steps").execute(app, history, "2")
        self.assertIn("нет шага 2", app.ui.console.file.getvalue())
        app.commands.get("/steps").execute(app, history, "abc")
        self.assertIn("использование: /steps", app.ui.console.file.getvalue())
        app.commands.get("/steps").execute(app, history, "all")
        self.assertIn("UNIQUE_FILE_CONTENT_123", app.ui.console.file.getvalue())

        app.session.steps.clear()
        before = len(app.ui.console.file.getvalue())
        app.commands.get("/steps").execute(app, history, "")
        out = app.ui.console.file.getvalue()[before:]
        self.assertIn("шагов агента пока нет", out)

    def test_slash_commands_basic(self):
        app = self.make_app()
        reg = app.commands
        self.assertIsNotNone(reg.get("/help"))
        self.assertIsNotNone(reg.get("/exit"))
        self.assertIsNotNone(reg.get("/quit"))
        self.assertIsNotNone(reg.get("/doctor"))
        self.assertTrue(reg.get("/exit").execute(app, [], "").should_exit)

        # /lang
        reg.get("/lang").execute(app, [], "en")
        self.assertEqual(app.config.lang, "en")
        reg.get("/lang").execute(app, [], "ru")
        self.assertEqual(app.config.lang, "ru")

        # /mode and /plan
        reg.get("/mode").execute(app, [], "read-only")
        self.assertEqual(app.config.mode, "read-only")
        reg.get("/mode").execute(app, [], "ask")
        self.assertEqual(app.config.mode, "ask")
        reg.get("/plan").execute(app, [], "on")
        self.assertTrue(app.config.plan_mode)
        reg.get("/plan").execute(app, [], "off")
        self.assertFalse(app.config.plan_mode)
        reg.get("/read-only").execute(app, [], "")
        self.assertEqual(app.config.mode, "read-only")
        reg.get("/full-auto").execute(app, [], "")
        self.assertEqual(app.config.mode, "full-auto")

        # /model
        reg.get("/model").execute(app, [], "GigaChat/GigaChat-2")
        self.assertEqual(app.config.model, "GigaChat/GigaChat-2")
        reg.get("/model").execute(app, [], "list")

        # /help, /context, /permissions, /config, /session
        reg.get("/help").execute(app, [], "")
        reg.get("/context").execute(app, [], "")
        reg.get("/permissions").execute(app, [], "")
        reg.get("/config").execute(app, [], "")
        reg.get("/session").execute(app, [], "")
        reg.get("/session").execute(app, [], "list")

        # /clear, /reset, /new, /exit
        history = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
        res = reg.get("/clear").execute(app, history, "")
        self.assertEqual(len(res.history), 1)
        res = reg.get("/reset").execute(app, history, "")
        self.assertEqual(app.session.tokens_est, 0)
        old_id = app.session.id
        res = reg.get("/new").execute(app, history, "")
        self.assertNotEqual(app.session.id, old_id)

    def test_model_command_rejects_unknown_model(self):
        app = self.make_app(mode="ask")
        before = app.config.model
        app.commands.get("/model").execute(app, [], "--help")
        self.assertEqual(app.config.model, before)
        self.assertIn("неизвестная модель", app.ui.console.file.getvalue())

    def test_invalid_config_model_falls_back_to_default(self):
        from giga_cli.constants import DEFAULT_MODEL

        store = ConfigStore(self.tmp / ".giga")
        config = store.load()
        config.model = "--help"
        ui = UI(console=Console(file=io.StringIO(), force_terminal=False, color_system=None))
        app = GigaApp(config=config, store=store, workdir=self.tmp, ui=ui, llm=GigaLLM(FakeClient(), "m"))
        try:
            self.assertEqual(app.config.model, DEFAULT_MODEL)
            self.assertEqual(app.llm.model, DEFAULT_MODEL)
            self.assertIn("не поддерживается", ui.console.file.getvalue())
        finally:
            app.close()

    def test_import_export_roundtrip(self):
        app = self.make_app()
        app.session.log_transcript("user", "привет")
        app.session.log_transcript("assistant", "здравствуйте")
        app.commands.get("/export").execute(app, [], "dial.md")
        self.assertTrue((self.tmp / "dial.md").exists())

        history = app.agent.build_history()
        res = app.commands.get("/import").execute(app, history, "dial.md")
        self.assertEqual(len(res.history), 3)
        self.assertEqual(res.history[1]["role"], "user")
        self.assertEqual(res.history[2]["role"], "assistant")

    def test_one_shot_task(self):
        app = self.make_app(responses=[[chunk_content("Готово")]])
        code = app.run_task("привет")
        self.assertEqual(code, 0)

    def test_add_skips_protected_and_env(self):
        app = self.make_app()
        (self.tmp / ".env").write_text("GIGACHAT_API_KEY=secret\n", encoding="utf-8")
        (self.tmp / "code.py").write_text("print(1)\n", encoding="utf-8")
        app.commands.get("/add").execute(app, [], ".")
        files = [p for p, _ in app.session.context_files]
        self.assertIn("code.py", files)
        self.assertFalse(any(p == ".env" or p.endswith("/.env") for p in files))
        app.commands.get("/add").execute(app, [], ".env")
        self.assertFalse(any(p == ".env" or p.endswith("/.env") for p, _ in app.session.context_files))

    def test_export_rejects_outside_workdir_and_protected(self):
        app = self.make_app()
        outside = self.tmp.parent / "giga_escape_export.md"
        if outside.exists():
            outside.unlink()
        app.commands.get("/export").execute(app, [], "../giga_escape_export.md")
        self.assertFalse(outside.exists())
        app.commands.get("/export").execute(app, [], ".env")
        self.assertFalse((self.tmp / ".env").exists())
        out = app.ui.console.file.getvalue()
        self.assertIn("вне рабочей папки", out)

    def test_git_arguments_and_github_issue(self):
        from giga_cli.commands import dev_cmds

        app = self.make_app(mode="full-auto")
        sent = []
        app.run_shell = lambda cmd: sent.append(cmd)
        original_which = dev_cmds.which
        dev_cmds.which = lambda name: name if name in ("git", "gh") else original_which(name)
        try:
            app.commands.get("/git").execute(app, [], "diff HEAD~1")
            app.commands.get("/git").execute(app, [], "log -5")
            app.commands.get("/git").execute(app, [], 'commit -m "feat: test"')
            app.commands.get("/github").execute(app, [], "issue 123")
        finally:
            dev_cmds.which = original_which
        self.assertEqual(sent, [
            "git diff HEAD~1",
            "git log -5",
            'git commit -m "feat: test"',
            "gh issue 123",
        ])

    def test_test_lint_fmt_missing_tools(self):
        from giga_cli.commands import dev_cmds

        app = self.make_app(mode="full-auto")
        (self.tmp / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")
        sent = []
        app.run_shell = lambda cmd: sent.append(cmd)
        original = dev_cmds._has_module
        dev_cmds._has_module = lambda name: False
        try:
            app.commands.get("/lint").execute(app, [], "")
            app.commands.get("/fmt").execute(app, [], "")
            app.commands.get("/test").execute(app, [], "")
        finally:
            dev_cmds._has_module = original
        self.assertEqual(sent, [])
        out = app.ui.console.file.getvalue()
        self.assertIn("ruff не установлен", out)
        self.assertIn("pytest не установлен", out)

    def test_read_only_full_auto_persist(self):
        app = self.make_app(mode="ask")
        app.commands.get("/read-only").execute(app, [], "")
        self.assertEqual(app.store.load().mode, "read-only")
        app.commands.get("/full-auto").execute(app, [], "")
        self.assertEqual(app.store.load().mode, "full-auto")

    def test_registry_names(self):
        names = set(build_command_registry().names())
        for required in ("/help", "/mode", "/plan", "/add", "/rm", "/grep", "/diff", "/revert",
                         "/restore", "/run", "/test", "/lint", "/fmt", "/git", "/github", "/jobs",
                         "/kill", "/session", "/steps", "/doctor", "/compact", "/export", "/import", "/new",
                         "/constitution", "/prompt", "/prompts"):
            self.assertIn(required, names)


class FakeConsoleInput:
    def __init__(self, lines):
        self._lines = list(lines)
        self.prompts = []

    def read(self, prompt="you ▸ "):
        self.prompts.append(prompt)
        if not self._lines:
            raise EOFError
        return self._lines.pop(0)


class TestInputUX(BaseCase):
    def test_completer_commands_and_paths(self):
        if not HAS_PROMPT_TOOLKIT:
            self.skipTest("prompt_toolkit не установлен")
        from prompt_toolkit.completion import CompleteEvent
        from prompt_toolkit.document import Document

        (self.tmp / "code.py").write_text("x", encoding="utf-8")
        (self.tmp / "sub").mkdir()
        (self.tmp / "sub" / "inner.txt").write_text("x", encoding="utf-8")
        completer = GigaCompleter(self.tmp, lambda: ["/help", "/add", "/exit"])

        def complete(text):
            document = Document(text, len(text))
            return [c.text for c in completer.get_completions(document, CompleteEvent())]

        self.assertIn("/help", complete("/he"))
        self.assertIn("/add", complete("/"))
        self.assertIn("code.py", complete("/add co"))
        self.assertIn("sub/", complete("/add su"))
        self.assertIn("inner.txt", complete("/add sub/in"))
        self.assertNotIn("/exit", complete("/he"))

    def test_build_console_input(self):
        ui = UI(console=Console(file=io.StringIO(), force_terminal=False, color_system=None))
        console_input = build_console_input(
            self.tmp, self.tmp / ".giga" / "history.txt", lambda: ["/help"], ui
        )
        self.assertTrue(hasattr(console_input, "read"))
        self.assertIsInstance(console_input, PlainConsoleInput)  # тесты идут без TTY

    def test_key_bindings_build(self):
        if not HAS_PROMPT_TOOLKIT:
            self.skipTest("prompt_toolkit не установлен")
        from giga_cli.input_ux import build_key_bindings

        kb = build_key_bindings()
        self.assertIsNotNone(kb)

    def test_fallback_without_tty(self):
        # в тестовой среде stdin не TTY → должен использоваться безопасный fallback
        ui = UI(console=Console(file=io.StringIO(), force_terminal=False, color_system=None))
        console_input = build_console_input(
            self.tmp, self.tmp / ".giga" / "history.txt", lambda: ["/help"], ui
        )
        self.assertIsInstance(console_input, PlainConsoleInput)

    def test_interrupt_watcher(self):
        with InterruptWatcher() as watcher:
            self.assertFalse(watcher.cancelled.is_set())

    def test_agent_cancel_event(self):
        app = self.make_app(responses=[[chunk_content("текст")]])
        history = app.agent.build_history() + [{"role": "user", "content": "hi"}]
        event = threading.Event()
        event.set()
        ans = app.agent.ask(history, cancel_event=event)
        self.assertTrue(ans.startswith("⏹"), ans)

    def test_interactive_loop_with_input(self):
        fake_input = FakeConsoleInput(["/mode", "/exit"])
        app = self.make_app(mode="ask", console_input=fake_input)
        app.run_interactive()
        self.assertEqual(app.config.mode, "ask")
        self.assertEqual(len(fake_input.prompts), 2)

    def test_lang_change_updates_system_prompt_immediately(self):
        app = self.make_app(
            mode="ask",
            responses=[[chunk_content("Hi")]],
            console_input=FakeConsoleInput(["/lang en", "hello", "/exit"]),
        )
        app.run_interactive()
        calls = app.llm._client.chat.completions.calls
        self.assertEqual(len(calls), 1)
        system = calls[0]["messages"][0]
        self.assertEqual(system["role"], "system")
        self.assertIn("Answer in English.", system["content"])
        self.assertNotIn("Отвечай на русском", system["content"])

    def test_mode_lang_updates_existing_history(self):
        app = self.make_app(mode="ask")
        history = app.agent.build_history()
        self.assertIn("Отвечай на русском", history[0]["content"])
        app.commands.get("/mode").execute(app, history, "lang en")
        self.assertIn("Answer in English.", history[0]["content"])
        app.commands.get("/lang").execute(app, history, "ru")
        self.assertIn("Отвечай на русском", history[0]["content"])

    def test_lang_en_translates_interface_immediately(self):
        app = self.make_app(mode="ask")
        app.run_interactive = None  # не запускаем цикл
        self.assertEqual(app.ui.lang, "ru")
        self.assertIn("рабочая папка", app.ui.tr("banner_workspace"))
        app.commands.get("/lang").execute(app, app.agent.build_history(), "en")
        self.assertEqual(app.config.lang, "en")
        self.assertEqual(app.ui.lang, "en")
        self.assertEqual(app.ui.tr("banner_workspace"), "working directory")
        self.assertEqual(app.config.lang, "en")
        app.commands.get("/help").execute(app, [], "")
        help_output = app.ui.console.file.getvalue()
        self.assertIn("Giga CLI — help", help_output)
        self.assertNotIn("Справка", help_output)
        app.commands.get("/lang").execute(app, app.agent.build_history(), "ru")
        self.assertEqual(app.ui.lang, "ru")
        self.assertEqual(app.ui.tr("banner_workspace"), "рабочая папка")

    def test_lang_menu_uses_selector_with_arrow_choice(self):
        from giga_cli.selector import Choice, Selector

        class FakeSelector(Selector):
            def __init__(self, picked):
                self.picked = picked
                self.calls = []

            def select(self, prompt, options, default=None):
                self.calls.append((prompt, list(options), default))
                return self.picked

        app = self.make_app(mode="ask")
        selector = FakeSelector("en")
        app.ui.selector = selector
        history = app.agent.build_history()
        app.commands.get("/lang").execute(app, history, "")
        self.assertEqual(len(selector.calls), 1)
        prompt, options, default = selector.calls[0]
        self.assertEqual([o.value for o in options], ["ru", "en"])
        self.assertEqual(default, "ru")
        self.assertIn("ru", options[0].label)
        self.assertEqual(app.config.lang, "en")
        self.assertEqual(app.ui.lang, "en")
        self.assertIn("Answer in English.", history[0]["content"])

    def test_mode_and_theme_menus_return_selected_value(self):
        from giga_cli.selector import Selector

        class FakeSelector(Selector):
            def __init__(self, picked):
                self.picked = picked
                self.calls = []

            def select(self, prompt, options, default=None):
                self.calls.append((prompt, [o.value for o in options], default))
                return self.picked

        app = self.make_app(mode="ask")
        selector = FakeSelector("full-auto")
        app.ui.selector = selector
        app.commands.get("/mode").execute(app, [], "")
        self.assertEqual(selector.calls[0][1], ["ask", "full-auto", "read-only"])
        self.assertEqual(app.config.mode, "full-auto")

        selector.picked = "dark"
        app.commands.get("/theme").execute(app, [], "")
        self.assertIn("dark", selector.calls[-1][1])
        self.assertEqual(app.config.theme, "dark")

    def test_approver_confirmation_uses_allow_deny_menu(self):
        from giga_cli.selector import Selector

        class FakeSelector(Selector):
            def __init__(self, picked):
                self.picked = picked
                self.calls = []

            def select(self, prompt, options, default=None):
                self.calls.append((prompt, list(options), default))
                return self.picked

        app = self.make_app(mode="ask")
        selector = FakeSelector("yes")
        app.ui.selector = selector
        allowed = app.approver.confirm("command", "ls -la")
        self.assertTrue(allowed)
        prompt, options, default = selector.calls[0]
        self.assertEqual([o.value for o in options], ["yes", "no"])
        self.assertTrue(options[0].label.startswith("Разрешить"))
        self.assertEqual(options[1].label, "Отказать")
        self.assertIn("ls -la", prompt)
        self.assertEqual(default, "no")

        selector.picked = "no"
        self.assertFalse(app.approver.confirm("command", "rm -rf x"))

        selector.picked = None
        self.assertFalse(app.approver.confirm("command", "rm -rf x"))

    def test_english_keybindings_and_doctor(self):
        app = self.make_app(mode="ask")
        app.commands.get("/lang").execute(app, app.agent.build_history(), "en")
        app.commands.get("/keybindings").execute(app, [], "")
        output = app.ui.console.file.getvalue()
        self.assertIn("send message", output)
        self.assertNotIn("отправить сообщение", output)

    def test_banner_shows_prominent_warning_ru_and_en(self):
        app = self.make_app(mode="ask")
        app.ui.banner(app.config, self.tmp)
        output = app.ui.console.file.getvalue()
        self.assertIn("ВНИМАТЕЛЬНО ПРОВЕРЯЙТЕ ЗАПРОСЫ АГЕНТА", output)
        self.assertIn("внешние сервисы", output)
        self.assertIn("конфиденциальные данные", output)
        self.assertIn("как есть", output)
        self.assertIn("на свой страх и риск", output)
        self.assertIn("не несёт ответственности", output)

        app.ui.set_language("en")
        app.ui.console.file.seek(0)
        app.ui.console.file.truncate(0)
        app.ui.banner(app.config, self.tmp)
        output_en = app.ui.console.file.getvalue()
        self.assertIn("CAREFULLY REVIEW AGENT REQUESTS", output_en)
        self.assertIn("external services", output_en)
        self.assertIn("as is", output_en)
        self.assertIn("own risk", output_en)
        self.assertIn("not liable", output_en)


class TestProjectLayer(BaseCase):
    def _write_hook(self, name: str, body: str) -> Path:
        hooks_dir = self.tmp / ".giga" / "hooks"
        hooks_dir.mkdir(parents=True, exist_ok=True)
        path = hooks_dir / name
        path.write_text(body, encoding="utf-8")
        return path

    def test_local_config_merge(self):
        global_store = ConfigStore(self.tmp / "home" / ".giga")
        cfg = global_store.load()
        cfg.model = "GigaChat/GigaChat-2"
        cfg.lang = "en"
        cfg.perm_allow = ["ls"]
        cfg.custom_commands = {"global": "скажи привет"}
        global_store.save(cfg)

        project = self.tmp / "proj"
        (project / ".giga").mkdir(parents=True)
        (project / ".giga" / "config.toml").write_text(
            'mode = "full-auto"\nmodel = "GigaChat/GigaChat-Pro"\n\n[commands]\n"local" = "сделай х"\n',
            encoding="utf-8",
        )
        merged = global_store.load(workdir=project)
        self.assertEqual(merged.mode, "full-auto")
        self.assertEqual(merged.model, "GigaChat/GigaChat-Pro")
        self.assertEqual(merged.lang, "en")
        self.assertEqual(merged.perm_allow, ["ls"])
        self.assertIn("local", merged.custom_commands)
        self.assertIn("global", merged.custom_commands)

    def test_rules_in_system_prompt(self):
        app = self.make_app()
        (self.tmp / "GIGA.md").write_text("Правило GIGA", encoding="utf-8")
        rules_dir = self.tmp / ".giga" / "rules"
        rules_dir.mkdir(parents=True, exist_ok=True)
        (rules_dir / "style.md").write_text("Правило стиля проекта", encoding="utf-8")
        prompt = app.agent.system_prompt()
        self.assertIn("Правило GIGA", prompt)
        self.assertIn("Правило стиля проекта", prompt)

    def test_user_constitution_loaded_into_system_prompt(self):
        app = self.make_app(mode="ask")
        path = app.store.constitution_file
        self.assertEqual(path, self.tmp / ".giga_cli" / "giga.md")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("# giga.md\nВсегда отвечай кратко и по делу.\n", encoding="utf-8")
        prompt = app.agent.system_prompt()
        self.assertIn("Всегда отвечай кратко и по делу.", prompt)
        self.assertIn("Конституция пользователя", prompt)

    def test_constitution_interview_writes_giga_md(self):
        from giga_cli.constitution import run_constitution_interview

        app = self.make_app(mode="ask")
        answers = iter([
            "Аслан, разработчик",
            "Помогать с кодом",
            "Кратко",
            "Python, Windows",
            "Писать тесты",
            "Не трогать прод",
        ])
        app.ui.input = lambda prompt: next(answers)
        calls = []

        def fake_complete(messages, max_tokens=900, temperature=0.3, stream=False):
            calls.append(messages)
            return (
                "```markdown\n# giga.md — конституция пользователя\n\n"
                "## Профиль пользователя\n- Аслан, разработчик\n```"
            )

        app.llm.complete = fake_complete
        ok = run_constitution_interview(app)
        self.assertTrue(ok)
        path = app.store.constitution_file
        self.assertTrue(path.exists())
        text = path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# giga.md — конституция пользователя"))
        self.assertIn("Аслан, разработчик", text)
        self.assertEqual(len(calls), 1)
        self.assertIn("Помогать с кодом", calls[0][1]["content"])

    def test_constitution_interview_falls_back_to_template(self):
        from giga_cli.constitution import run_constitution_interview

        app = self.make_app(mode="ask")
        answers = iter(["Иван", "", "", "Go", "", "Без удаления файлов"])
        app.ui.input = lambda prompt: next(answers)

        def fail(*args, **kwargs):
            raise RuntimeError("offline")

        app.llm.complete = fail
        ok = run_constitution_interview(app)
        self.assertTrue(ok)
        text = app.store.constitution_file.read_text(encoding="utf-8")
        self.assertIn("# giga.md — конституция пользователя", text)
        self.assertIn("## Профиль пользователя", text)
        self.assertIn("- Иван", text)
        self.assertIn("- не указано", text)
        self.assertIn("- Без удаления файлов", text)

    def test_constitution_command_show_and_setup(self):
        app = self.make_app(mode="ask")
        target = app.store.constitution_file
        app.commands.get("/constitution").execute(app, [], "")
        self.assertIn("giga.md ещё не создан", app.ui.console.file.getvalue())

        answers = iter(["Тест", "Цель", "Стиль", "Стек", "Правила", "Ограничения"])
        app.ui.input = lambda prompt: next(answers)
        app.llm.complete = lambda messages, **kwargs: (
            "# giga.md — конституция пользователя\n\n## Профиль пользователя\n- Тест"
        )
        history = app.agent.build_history()
        app.commands.get("/constitution").execute(app, history, "setup")
        self.assertTrue(target.exists())
        self.assertIn("Тест", history[0]["content"])
        app.commands.get("/constitution").execute(app, history, "")
        self.assertIn("giga.md:", app.ui.console.file.getvalue())
        app.commands.get("/constitution").execute(app, history, "bad")
        self.assertIn("использование: /constitution", app.ui.console.file.getvalue())

    def test_first_run_offers_constitution_once(self):
        app = self.make_app(mode="ask")
        app.ui.confirm = lambda prompt, default=False, **kwargs: False
        with unittest.mock.patch("giga_cli.app.sys.stdin") as fake_stdin, \
                unittest.mock.patch.object(Console, "is_terminal", new_callable=unittest.mock.PropertyMock, return_value=True):
            fake_stdin.isatty.return_value = True
            app.maybe_setup_constitution()
        self.assertTrue(app.config.constitution_prompted)
        self.assertIn("giga.md", app.ui.console.file.getvalue())
        self.assertFalse(app.store.constitution_file.exists())

        # повторно не предлагает
        app.ui.confirm = lambda prompt, default=False, **kwargs: self.fail("повторное предложение")
        app.config.constitution_prompted = True
        app.maybe_setup_constitution()

    def test_prompt_templates_command(self):
        app = self.make_app()
        prompts_dir = self.tmp / ".giga" / "prompts"
        prompts_dir.mkdir(parents=True, exist_ok=True)
        (prompts_dir / "greet.md").write_text("Приветствуй пользователя", encoding="utf-8")

        self.assertIs(app.commands.get("/prompts"), app.commands.get("/prompt"))
        command = app.commands.get("/prompt")
        res = command.execute(app, [], "")
        self.assertIsNone(res.prompt)
        res = command.execute(app, [], "greet")
        self.assertEqual(res.prompt, "Приветствуй пользователя")
        res = command.execute(app, [], "greet срочно")
        self.assertTrue(res.prompt and res.prompt.endswith("срочно"))
        res = command.execute(app, [], "missing")
        self.assertIsNone(res.prompt)

    def test_prompt_template_sent_to_agent(self):
        app = self.make_app(responses=[[chunk_content("Ответ")]])
        prompts_dir = self.tmp / ".giga" / "prompts"
        prompts_dir.mkdir(parents=True, exist_ok=True)
        (prompts_dir / "greet.md").write_text("Поздоровайся", encoding="utf-8")
        app.console_input = FakeConsoleInput(["/prompt greet", "/exit"])
        app.run_interactive()
        calls = app.llm._client.chat.completions.calls
        self.assertEqual(len(calls), 1)
        user_msgs = [m for m in calls[0]["messages"] if m["role"] == "user"]
        self.assertIn("Поздоровайся", user_msgs[-1]["content"])

    def test_commit_template(self):
        from giga_cli.commands import dev_cmds

        app = self.make_app()
        project_giga = self.tmp / ".giga"
        project_giga.mkdir(parents=True, exist_ok=True)
        (project_giga / "commit_template.txt").write_text(
            "# комментарий\nfeat: {session_id}\n", encoding="utf-8"
        )
        sent = []
        app.run_shell = lambda cmd: sent.append(cmd)
        original_which = dev_cmds.which
        dev_cmds.which = lambda name: "git" if name == "git" else original_which(name)
        try:
            app.commands.get("/git").execute(app, [], "commit")
        finally:
            dev_cmds.which = original_which
        self.assertEqual(sent, [f'git commit -m "feat: {app.session.id}"'])

    def test_hook_before_edit_deny_and_after_edit_message(self):
        app = self.make_app()
        self._write_hook(
            "before_edit.py",
            "import sys, json\n"
            "data = json.load(sys.stdin)\n"
            "print(json.dumps({'decision': 'deny', 'reason': 'нельзя править'}))\n",
        )
        result = app.tools.execute("write_file", {"path": "blocked.txt", "content": "x"}, app.masker)
        self.assertIn("⛔ запрещено хуком before_edit", result)
        self.assertIn("нельзя править", result)
        self.assertFalse((self.tmp / "blocked.txt").exists())

        (self.tmp / ".giga" / "hooks" / "before_edit.py").unlink()
        self._write_hook(
            "after_edit_notify.py",
            "import json\nprint(json.dumps({'decision': 'allow', 'reason': 'после правки'}))\n",
        )
        result = app.tools.execute("write_file", {"path": "allowed.txt", "content": "ok"}, app.masker)
        self.assertIn("✅ файл записан", result)
        self.assertIn("🔔 после правки", result)
        self.assertTrue((self.tmp / "allowed.txt").exists())
        events = (app.session.dir() / "events.jsonl").read_text(encoding="utf-8")
        self.assertIn('"hook"', events)

    def test_hook_before_command_deny(self):
        app = self.make_app()
        self._write_hook(
            "before_command.py",
            "import json\nprint(json.dumps({'allow': False, 'reason': 'нельзя команду'}))\n",
        )
        result = app.runner.run("echo hi")
        self.assertIn("⛔ запрещено хуком before_command", result)
        self.assertIn("нельзя команду", result)

    def test_hook_after_command_and_on_error(self):
        import sys as _sys

        app = self.make_app()
        self._write_hook(
            "after_command.py",
            "import sys, json, pathlib\n"
            "data = json.load(sys.stdin)\n"
            "pathlib.Path(data['workdir'], 'after_marker.json').write_text("
            "json.dumps(data, ensure_ascii=False), encoding='utf-8')\n"
            "print(json.dumps({'decision': 'allow'}))\n",
        )
        self._write_hook(
            "on_error.py",
            "import sys, json, pathlib\n"
            "data = json.load(sys.stdin)\n"
            "pathlib.Path(data['workdir'], 'on_error_marker.json').write_text("
            "json.dumps(data, ensure_ascii=False), encoding='utf-8')\n"
            "print(json.dumps({'decision': 'allow'}))\n",
        )
        command = f'"{_sys.executable}" -c "import sys; sys.exit(3)"'
        result = app.runner.run(command)
        self.assertIn("exit code: 3", result)
        after_marker = self.tmp / "after_marker.json"
        error_marker = self.tmp / "on_error_marker.json"
        self.assertTrue(after_marker.exists())
        self.assertTrue(error_marker.exists())
        error_payload = json.loads(error_marker.read_text(encoding="utf-8"))
        self.assertEqual(error_payload["event"], "on_error")
        self.assertEqual(error_payload["rc"], 3)


class TestSettingsAndStubs(BaseCase):
    def test_configure_utf8_stdio_enables_cyrillic_output(self):
        from giga_cli.utils import configure_utf8_stdio

        raw = io.BytesIO()
        stream = io.TextIOWrapper(raw, encoding="cp1252", errors="strict")
        configure_utf8_stdio([stream])
        stream.write("Готово")
        stream.flush()
        self.assertEqual(raw.getvalue(), "Готово".encode("utf-8"))

    def test_theme_config_and_command(self):
        app = self.make_app(mode="ask")
        self.assertEqual(app.config.theme, "auto")
        self.assertEqual(app.ui.theme.name, "auto")
        command = app.commands.get("/theme")
        command.execute(app, [], "dark")
        self.assertEqual(app.config.theme, "dark")
        self.assertEqual(app.ui.theme.name, "dark")
        self.assertEqual(app.store.load().theme, "dark")
        command.execute(app, [], "light")
        self.assertEqual(app.ui.theme.name, "light")
        command.execute(app, [], "unknown")
        self.assertEqual(app.config.theme, "light")
        command.execute(app, [], "list")
        command.execute(app, [], "")

    def test_permissions_edit(self):
        from giga_cli.constants import PERM_ALLOW_DEFAULT, PERM_DENY_DEFAULT

        app = self.make_app(mode="ask")
        command = app.commands.get("/permissions")

        command.execute(app, [], "allow make test")
        self.assertIn("make test", app.config.perm_allow)
        self.assertIn("make test", app.store.load().perm_allow)

        command.execute(app, [], "allow curl")
        self.assertIn("curl", app.config.perm_allow)
        command.execute(app, [], "deny curl")
        self.assertIn("curl", app.config.perm_deny)
        self.assertNotIn("curl", app.config.perm_allow)
        self.assertIn("curl", app.store.load().perm_deny)

        command.execute(app, [], 'remove "curl"')
        self.assertNotIn("curl", app.config.perm_deny)
        self.assertNotIn("curl", app.config.perm_allow)

        command.execute(app, [], "")
        command.execute(app, [], "edit")
        command.execute(app, [], "allow")
        command.execute(app, [], "remove missing-pattern")
        command.execute(app, [], "bogus")

        command.execute(app, [], "reset")
        self.assertEqual(app.config.perm_allow, PERM_ALLOW_DEFAULT)
        self.assertEqual(app.config.perm_deny, PERM_DENY_DEFAULT)

    def test_update_command(self):
        from giga_cli.commands.meta_cmds import UpdateCommand
        from giga_cli.constants import VERSION

        class FakeChecker:
            def __init__(self, version):
                self.version = version

            def latest_version(self):
                return self.version

        app = self.make_app(mode="ask")
        sent = []
        app.run_shell = lambda cmd: sent.append(cmd)
        app.ui.confirm = lambda *a, **k: True

        UpdateCommand(FakeChecker("9.9.9")).execute(app, [], "")
        self.assertEqual(sent, ["pip install -U giga-cli"])

        sent.clear()
        UpdateCommand(FakeChecker(VERSION)).execute(app, [], "")
        self.assertEqual(sent, [])

        UpdateCommand(FakeChecker(None)).execute(app, [], "")
        self.assertEqual(sent, [])

    def test_keybindings_and_font(self):
        from giga_cli.input_ux import KEYBINDINGS

        app = self.make_app(mode="ask")
        self.assertTrue(len(KEYBINDINGS) >= 5)
        app.commands.get("/keybindings").execute(app, [], "")
        app.commands.get("/keybindings").execute(app, [], "edit")
        app.commands.get("/font").execute(app, [], "")

    def test_build_llm_prompts_and_saves_key_in_user_dir(self):
        from giga_cli.llm import build_llm

        env_dir = self.tmp / "user_giga"

        class FakeUI:
            def __init__(self):
                self.notes = []
                self.errors = []
                self.prompts = []

            def input(self, prompt):
                self.prompts.append(prompt)
                return "test-key-12345"

            def password(self, prompt):
                self.prompts.append(prompt)
                return "test-key-12345"

            def print(self, message):
                self.notes.append(message)

            def tr(self, key, **kwargs):
                from giga_cli.i18n import translate

                return translate("ru", key, **kwargs)

            def error(self, message):
                self.errors.append(message)

        saved = {k: os.environ.pop(k) for k in ("GIGACHAT_API_KEY", "API_KEY") if k in os.environ}
        # API_KEY больше не должен подхватываться как ключ GigaChat
        os.environ["API_KEY"] = "unrelated-key-must-be-ignored"
        try:
            ui = FakeUI()
            llm = build_llm(ui, env_dir=env_dir)
            self.assertEqual(llm.model, "GigaChat/GigaChat-4-708B-A41")
            self.assertEqual(len(ui.prompts), 1)
            self.assertEqual(llm._client.api_key, "test-key-12345")
            env_file = env_dir / ".env"
            self.assertTrue(env_file.exists())
            content = env_file.read_text(encoding="utf-8")
            self.assertIn("GIGACHAT_API_KEY", content)
            self.assertIn("test-key-12345", content)
        finally:
            os.environ.pop("GIGACHAT_API_KEY", None)
            os.environ.pop("API_KEY", None)
            os.environ.update(saved)

    def test_build_llm_reset_key_clears_old_and_prompts_new(self):
        from giga_cli.llm import build_llm

        env_dir = self.tmp / "user_giga"
        env_dir.mkdir(parents=True, exist_ok=True)
        env_file = env_dir / ".env"
        env_file.write_text(
            "OTHER_SETTING=keep-me\nGIGACHAT_API_KEY=old-key-111\nexport GIGACHAT_API_KEY=old-key-222\n",
            encoding="utf-8",
        )

        class FakeUI:
            def __init__(self):
                self.notes = []
                self.errors = []
                self.prompts = []

            def password(self, prompt):
                self.prompts.append(prompt)
                return "new-key-333"

            def print(self, message):
                self.notes.append(message)

            def tr(self, key, **kwargs):
                from giga_cli.i18n import translate

                return translate("ru", key, **kwargs)

            def error(self, message):
                self.errors.append(message)

        saved = {k: os.environ.pop(k) for k in ("GIGACHAT_API_KEY",) if k in os.environ}
        os.environ["GIGACHAT_API_KEY"] = "old-env-key"
        try:
            ui = FakeUI()
            llm = build_llm(ui, env_dir=env_dir, reset_key=True)
            self.assertEqual(llm._client.api_key, "new-key-333")
            self.assertEqual(os.environ.get("GIGACHAT_API_KEY"), "new-key-333")
            content = env_file.read_text(encoding="utf-8")
            self.assertIn("OTHER_SETTING=keep-me", content)
            self.assertNotIn("old-key-111", content)
            self.assertNotIn("old-key-222", content)
            self.assertIn("new-key-333", content)
            self.assertEqual(len(ui.prompts), 1)
            self.assertTrue(any("удалён" in note for note in ui.notes))
        finally:
            os.environ.pop("GIGACHAT_API_KEY", None)
            os.environ.update(saved)

    def test_build_llm_reset_key_empty_input_exits(self):
        from giga_cli.llm import build_llm

        env_dir = self.tmp / "user_giga_empty"
        env_dir.mkdir(parents=True, exist_ok=True)
        (env_dir / ".env").write_text("GIGACHAT_API_KEY=old\n", encoding="utf-8")

        class FakeUI:
            def __init__(self):
                self.errors = []

            def password(self, prompt):
                return "   "

            def print(self, message):
                pass

            def tr(self, key, **kwargs):
                from giga_cli.i18n import translate

                return translate("ru", key, **kwargs)

            def error(self, message):
                self.errors.append(message)

        saved = {k: os.environ.pop(k) for k in ("GIGACHAT_API_KEY",) if k in os.environ}
        os.environ["GIGACHAT_API_KEY"] = "old-env-key"
        try:
            with self.assertRaises(SystemExit) as ctx:
                build_llm(FakeUI(), env_dir=env_dir, reset_key=True)
            self.assertEqual(ctx.exception.code, 1)
            self.assertNotIn("GIGACHAT_API_KEY", os.environ)
            self.assertNotIn("old", (env_dir / ".env").read_text(encoding="utf-8"))
        finally:
            os.environ.pop("GIGACHAT_API_KEY", None)
            os.environ.update(saved)

    def test_cli_parser_api_flag(self):
        from giga_cli.cli import build_parser

        parser = build_parser()
        self.assertFalse(parser.parse_args([]).api)
        self.assertTrue(parser.parse_args(["--api"]).api)

    def test_giga_app_passes_reset_api_key_to_build_llm(self):
        from giga_cli.app import GigaApp

        store = ConfigStore(self.tmp / ".giga")
        config = store.load()
        ui = UI(console=Console(file=io.StringIO(), force_terminal=False, color_system=None))
        with unittest.mock.patch("giga_cli.app.build_llm", return_value=GigaLLM(FakeClient(), "m")) as mocked:
            app = GigaApp(config=config, store=store, workdir=self.tmp, ui=ui, reset_api_key=True)
            try:
                mocked.assert_called_once_with(ui, reset_key=True)
            finally:
                app.close()

    def test_ui_password_hides_input(self):
        console = Console(file=io.StringIO(), force_terminal=False, color_system=None)
        ui = UI(console=console)
        calls = {}

        def fake_input(prompt, **kwargs):
            calls["prompt"] = prompt
            calls["kwargs"] = kwargs
            return "secret-key"

        ui.console.input = fake_input
        self.assertEqual(ui.password("Ключ: "), "secret-key")
        self.assertTrue(calls["kwargs"].get("password"))

    def test_updater_versions(self):
        from giga_cli.updater import is_newer, version_tuple

        self.assertEqual(version_tuple("1.2"), (1, 2, 0))
        self.assertTrue(is_newer("0.5.0", "0.4.0"))
        self.assertTrue(is_newer("0.4.10", "0.4.2"))
        self.assertFalse(is_newer("0.4.0", "0.4.0"))
        self.assertFalse(is_newer(None, "0.4.0"))


class TestMCP(BaseCase):
    SERVER_CODE = (
        "import sys, json\n"
        "def send(obj):\n"
        "    sys.stdout.write(json.dumps(obj) + '\\n')\n"
        "    sys.stdout.flush()\n"
        "for line in sys.stdin:\n"
        "    line = line.strip()\n"
        "    if not line:\n"
        "        continue\n"
        "    try:\n"
        "        msg = json.loads(line)\n"
        "    except Exception:\n"
        "        continue\n"
        "    method = msg.get('method')\n"
        "    mid = msg.get('id')\n"
        "    if method == 'initialize':\n"
        "        send({'jsonrpc': '2.0', 'id': mid, 'result': {'protocolVersion': '2024-11-05', 'capabilities': {'tools': {}}, 'serverInfo': {'name': 'fake', 'version': '1.0'}}})\n"
        "    elif method == 'tools/list':\n"
        "        send({'jsonrpc': '2.0', 'id': mid, 'result': {'tools': [\n"
        "            {'name': 'echo', 'description': 'Echo tool', 'inputSchema': {'type': 'object', 'properties': {'text': {'type': 'string'}}, 'required': ['text']}},\n"
        "            {'name': 'fail', 'description': 'Fail tool', 'inputSchema': {'type': 'object', 'properties': {}}}]}})\n"
        "    elif method == 'tools/call':\n"
        "        params = msg.get('params', {})\n"
        "        tool = params.get('name')\n"
        "        args = params.get('arguments', {})\n"
        "        if tool == 'echo':\n"
        "            send({'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': 'echo:' + str(args.get('text', ''))}], 'isError': False}})\n"
        "        else:\n"
        "            send({'jsonrpc': '2.0', 'id': mid, 'result': {'content': [{'type': 'text', 'text': 'boom'}], 'isError': True}})\n"
        "    elif mid is not None:\n"
        "        send({'jsonrpc': '2.0', 'id': mid, 'error': {'code': -32601, 'message': 'method not found'}})\n"
    )

    def _setup_fake_server(self):
        server_path = self.tmp / "fake_mcp_server.py"
        server_path.write_text(self.SERVER_CODE, encoding="utf-8")
        mcp_dir = self.tmp / ".giga"
        mcp_dir.mkdir(parents=True, exist_ok=True)
        (mcp_dir / "mcp.json").write_text(
            json.dumps({
                "mcpServers": {
                    "fake": {"command": sys.executable, "args": [str(server_path)], "timeout": 10}
                }
            }, ensure_ascii=False),
            encoding="utf-8",
        )

    def test_mcp_tools_registered_and_called(self):
        self._setup_fake_server()
        app = self.make_app(mode="ask")
        try:
            self.assertIn("fake", app.mcp.clients)
            names = app.tools.names()
            self.assertIn("mcp__fake__echo", names)
            self.assertIn("mcp__fake__fail", names)
            result = app.tools.execute("mcp__fake__echo", {"text": "hi"}, app.masker)
            self.assertEqual(result, "echo:hi")
            result = app.tools.execute("mcp__fake__fail", {}, app.masker)
            self.assertIn("MCP-ошибка", result)
            self.assertIn("boom", result)
            self.assertIn("mcp__fake__echo", app.agent.system_prompt())
            app.commands.get("/mcp").execute(app, [], "")
            app.commands.get("/mcp").execute(app, [], "tools")
        finally:
            app.close()

    def test_mcp_reload_and_command(self):
        self._setup_fake_server()
        app = self.make_app(mode="ask")
        try:
            app.commands.get("/mcp").execute(app, [], "reload")
            self.assertIn("mcp__fake__echo", app.tools.names())
            self.assertTrue(app.mcp.clients["fake"].alive)
            self.assertEqual(len(app.mcp.adapters), 2)
        finally:
            app.close()

    def test_mcp_broken_server_no_crash(self):
        mcp_dir = self.tmp / ".giga"
        mcp_dir.mkdir(parents=True, exist_ok=True)
        (mcp_dir / "mcp.json").write_text(
            json.dumps({"mcpServers": {"broken": {"command": "definitely-not-existing-command-xyz"}}}),
            encoding="utf-8",
        )
        app = self.make_app(mode="ask")
        try:
            self.assertEqual(len(app.mcp.clients), 0)
            self.assertTrue(app.mcp.errors)
            app.commands.get("/mcp").execute(app, [], "")
        finally:
            app.close()

    def test_mcp_config_merge(self):
        from giga_cli.mcp import MCPManager

        home = self.tmp / "home" / ".giga"
        home.mkdir(parents=True)
        project = self.tmp / "proj"
        (project / ".giga").mkdir(parents=True)
        (home / "mcp.json").write_text(
            json.dumps({
                "mcpServers": {
                    "a": {"command": "python", "args": ["x"]},
                    "b": {"command": "python", "args": ["1"]},
                }
            }),
            encoding="utf-8",
        )
        (project / ".giga" / "mcp.json").write_text(
            json.dumps({"mcpServers": {"b": {"args": ["2"]}, "c": {"command": "node", "args": ["y"]}}}),
            encoding="utf-8",
        )
        manager = MCPManager(project, home)
        servers = manager.load_servers()
        self.assertIn("a", servers)
        self.assertIn("b", servers)
        self.assertIn("c", servers)
        self.assertEqual(servers["b"].args, ["2"])
        self.assertEqual(servers["b"].command, "python")


class TestMultimodal(BaseCase):
    def test_image_attached_for_vision_model(self):
        image = self.tmp / "pic.png"
        image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 16)
        app = self.make_app(mode="ask")
        self.assertTrue(app.multimodal.supports_vision())

        result = app.multimodal.build_user_content("опиши pic.png")
        self.assertIsInstance(result.content, list)
        self.assertEqual(len(result.content), 2)
        self.assertEqual(result.content[0], {"type": "text", "text": "опиши pic.png"})
        self.assertEqual(result.content[1]["type"], "image_url")
        self.assertTrue(result.content[1]["image_url"]["url"].startswith("data:image/png;base64,"))
        self.assertEqual(result.images, [str(image.resolve())])

    def test_image_not_attached_for_non_vision_model(self):
        image = self.tmp / "pic.png"
        image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 16)
        app = self.make_app(mode="ask")
        app.config.model = "GigaChat/GigaChat-2"

        result = app.multimodal.build_user_content("pic.png")
        self.assertIsInstance(result.content, str)
        self.assertTrue(result.warnings)
        self.assertIn("не поддерживает изображения", result.warnings[0])

    def test_image_outside_or_too_large_ignored(self):
        from giga_cli.multimodal import MAX_IMAGE_BYTES

        big = self.tmp / "big.png"
        with open(big, "wb") as f:
            f.truncate(MAX_IMAGE_BYTES + 1)
        app = self.make_app(mode="ask")

        result = app.multimodal.build_user_content("посмотри big.png")
        self.assertIsInstance(result.content, str)
        self.assertTrue(any("больше" in w for w in result.warnings))

        result = app.multimodal.build_user_content("посмотри ../outside.png")
        self.assertIsInstance(result.content, str)
        self.assertFalse(result.warnings)

    def test_interactive_message_with_image_goes_to_model(self):
        image = self.tmp / "shot.png"
        image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 16)
        app = self.make_app(
            mode="ask",
            responses=[[chunk_content("Вижу")]],
            console_input=FakeConsoleInput(["что на shot.png?", "/exit"]),
        )
        app.run_interactive()
        calls = app.llm._client.chat.completions.calls
        self.assertEqual(len(calls), 1)
        user_messages = [m for m in calls[0]["messages"] if m["role"] == "user"]
        content = user_messages[-1]["content"]
        self.assertIsInstance(content, list)
        self.assertEqual(content[1]["type"], "image_url")

    def test_pdf_extraction(self):
        from giga_cli.documents import extract_pdf_text

        pdf = self.tmp / "doc.pdf"
        pdf.write_bytes(b"%PDF-1.4 fake")
        fake_proc = SimpleNamespace(returncode=0, stdout="Текст PDF", stderr="")
        with unittest.mock.patch("giga_cli.documents.which", return_value="/bin/pdftotext"), \
             unittest.mock.patch("giga_cli.documents.subprocess.run", return_value=fake_proc):
            self.assertEqual(extract_pdf_text(pdf), "Текст PDF")

        with unittest.mock.patch("giga_cli.documents.which", return_value=None), \
             unittest.mock.patch("giga_cli.documents._extract_with_pypdf", return_value=None):
            result = extract_pdf_text(pdf)
            self.assertIn("pdftotext", result)
            self.assertIn("pypdf", result)

    def test_read_file_pdf_delegates_to_extractor(self):
        pdf = self.tmp / "doc.pdf"
        pdf.write_bytes(b"%PDF-1.4 fake")
        app = self.make_app(mode="ask")
        with unittest.mock.patch("giga_cli.documents.extract_pdf_text", return_value="PDF текст"):
            result = app.tools.execute("read_file", {"path": "doc.pdf"}, app.masker)
        self.assertIn("PDF", result)
        self.assertIn("PDF текст", result)


class TestContextUsage(BaseCase):
    def test_estimate_messages_tokens(self):
        from giga_cli.utils import estimate_messages_tokens

        messages = [
            {"role": "system", "content": "a" * 40},
            {"role": "user", "content": [
                {"type": "text", "text": "b" * 20},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}},
            ]},
        ]
        tokens = estimate_messages_tokens(messages)
        self.assertGreater(tokens, 1000)  # изображение даёт ~1000 токенов
        self.assertGreaterEqual(estimate_messages_tokens([]), 1)

    def test_context_line_displayed_under_answer(self):
        app = self.make_app(
            mode="ask",
            responses=[[chunk_content("Ответ")]],
            console_input=FakeConsoleInput(["привет", "/exit"]),
        )
        app.run_interactive()
        out = app.ui.console.file.getvalue()
        self.assertIn("контекст: ~", out)
        self.assertIn("/ 1 000 000 ток.", out)
        _, limit = app.agent.context_usage(app.agent.build_history())
        self.assertEqual(limit, app.config.max_tokens_per_session)
        self.assertEqual(limit, 1_000_000)

    def test_interactive_does_not_duplicate_question_or_answer(self):
        app = self.make_app(
            mode="ask",
            responses=[[chunk_content("Уникальный ответ модели")]],
            console_input=FakeConsoleInput(["привет", "/exit"]),
        )
        app.run_interactive()
        out = app.ui.console.file.getvalue()
        self.assertEqual(out.count("Уникальный ответ модели"), 1)
        self.assertEqual(out.count("🤖 Giga"), 1)
        self.assertNotIn("👤 Вы", out)

    def test_streamed_answer_panel_is_not_printed_again(self):
        app = self.make_app(
            mode="ask",
            responses=[[chunk_content("Потоковый ответ")]],
            console_input=FakeConsoleInput(["привет", "/exit"]),
        )
        with unittest.mock.patch.object(app.ui, "answer", wraps=app.ui.answer) as answer_mock:
            app.run_interactive()
        self.assertTrue(app.agent.last_answer_streamed)
        answer_mock.assert_not_called()
        out = app.ui.console.file.getvalue()
        self.assertEqual(out.count("Потоковый ответ"), 1)
        self.assertEqual(out.count("🤖 Giga"), 1)


if __name__ == "__main__":
    unittest.main()
