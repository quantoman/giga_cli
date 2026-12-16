"""Консольный UX: история ввода, автодополнение команд/путей, горячие клавиши, Esc-прерывание."""
from __future__ import annotations

import os
import sys
import threading
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Callable, Iterable, Optional

try:
    from prompt_toolkit import PromptSession
    from prompt_toolkit.completion import Completer, Completion
    from prompt_toolkit.formatted_text import ANSI
    from prompt_toolkit.history import FileHistory
    from prompt_toolkit.key_binding import KeyBindings

    HAS_PROMPT_TOOLKIT = True
except ImportError:  # pragma: no cover - окружение без prompt_toolkit
    HAS_PROMPT_TOOLKIT = False
    Completer = object  # type: ignore
    ANSI = None  # type: ignore

PLAIN_PROMPT = "you ▸ "
ANSI_PROMPT = "\x1b[1;32myou ▸ \x1b[0m"

KEYBINDINGS = (
    ("Enter", "отправить сообщение"),
    ("Alt+Enter", "перенос строки"),
    ("↑/↓", "история ввода"),
    ("Ctrl+R", "поиск по истории"),
    ("Tab", "автодополнение команд и путей"),
    ("Ctrl+K", "очистить строку ввода"),
    ("Ctrl+L", "перерисовать экран"),
    ("Ctrl+C", "прервать генерацию / выйти из ввода"),
    ("Ctrl+D", "выход (EOF)"),
    ("Esc", "прервать ответ агента (Windows)"),
)


def format_prompt(prompt: str = PLAIN_PROMPT, ansi_code: Optional[str] = None):
    """prompt_toolkit не разбирает ANSI в обычной строке — оборачиваем в ANSI()."""
    if HAS_PROMPT_TOOLKIT and prompt == PLAIN_PROMPT:
        return ANSI(ansi_code or ANSI_PROMPT)
    return prompt

# Команды, после которых аргумент — путь в рабочей папке
PATH_COMMANDS = ("/add", "/rm", "/restore", "/import", "/export", "/diff", "/revert", "/grep")
_SKIP_NAMES = {".git", "__pycache__", "node_modules", ".venv", "venv"}


class ConsoleInput(ABC):
    """Абстракция чтения строки пользователя."""

    @abstractmethod
    def read(self, prompt: str = PLAIN_PROMPT) -> str:
        """Прочитать строку; EOFError/KeyboardInterrupt пробрасываются в цикл приложения."""


class PlainConsoleInput(ConsoleInput):
    """Запасной вариант без prompt_toolkit: обычный console.input."""

    def __init__(self, ui):
        self.ui = ui

    def read(self, prompt: str = PLAIN_PROMPT) -> str:
        return self.ui.input(self.ui.prompt_markup())


if HAS_PROMPT_TOOLKIT:

    class GigaCompleter(Completer):
        """Дополняет /-команды и пути файлов в пределах рабочей папки."""

        def __init__(self, workdir: Path, command_names: Callable[[], Iterable[str]]):
            self.workdir = Path(workdir).resolve()
            self._command_names = command_names

        def get_completions(self, document, complete_event):
            text = document.text_before_cursor
            stripped = text.lstrip()

            # 1) автодополнение /-команд, пока не начат аргумент
            if stripped.startswith("/") and " " not in stripped:
                prefix = stripped.lower()
                for name in sorted(set(self._command_names())):
                    if name.lower().startswith(prefix):
                        yield Completion(name, start_position=-len(stripped))
                return

            # 2) пути для команд, принимающих файл/папку
            if stripped.startswith("/"):
                cmd, _, _rest = stripped.partition(" ")
                if cmd.lower() in PATH_COMMANDS:
                    word = document.get_word_before_cursor(WORD=True)
                    yield from self._path_completions(word)
                    return

            # 3) похожие на путь слова в обычном тексте (./, dir/, file.…)
            word = document.get_word_before_cursor(WORD=True)
            if word and ("/" in word or "\\" in word or word.startswith(".")):
                yield from self._path_completions(word)

        def _path_completions(self, word: str):
            normalized = word.replace("\\", "/")
            if "/" in normalized:
                dir_part, prefix = normalized.rsplit("/", 1)
            else:
                dir_part, prefix = "", normalized

            base = (self.workdir / dir_part).resolve() if dir_part else self.workdir
            try:
                base.relative_to(self.workdir)
            except ValueError:
                return
            if not base.is_dir():
                return
            try:
                entries = sorted(base.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
            except OSError:
                return
            for entry in entries:
                if entry.name in _SKIP_NAMES:
                    continue
                if entry.name.startswith(".") and not prefix.startswith("."):
                    continue
                if prefix and not entry.name.lower().startswith(prefix.lower()):
                    continue
                suffix = "/" if entry.is_dir() else ""
                yield Completion(
                    entry.name + suffix,
                    start_position=-len(prefix),
                    display=entry.name + suffix,
                )

    def build_key_bindings() -> KeyBindings:
        """Alt+Enter — перенос строки, Ctrl+K — очистить строку, Ctrl+L — перерисовать экран."""
        kb = KeyBindings()

        @kb.add("escape", "enter")
        def _newline(event):
            event.current_buffer.insert_text("\n")

        @kb.add("c-k")
        def _clear_line(event):
            event.current_buffer.reset()

        @kb.add("c-l")
        def _clear_screen(event):
            event.app.renderer.clear()
            event.app.invalidate()

        return kb

    class PromptToolkitConsoleInput(ConsoleInput):
        """Ввод через prompt_toolkit: история (↑/↓, Ctrl+R), Tab, горячие клавиши."""

        def __init__(
            self,
            workdir: Path,
            history_file: Path,
            command_names: Callable[[], Iterable[str]],
            prompt_ansi: Optional[Callable[[], str]] = None,
        ):
            history_file = Path(history_file)
            history_file.parent.mkdir(parents=True, exist_ok=True)
            self._prompt_ansi = prompt_ansi
            self._session = PromptSession(
                history=FileHistory(str(history_file)),
                completer=GigaCompleter(workdir, command_names),
                complete_while_typing=True,
                key_bindings=build_key_bindings(),
                multiline=False,
            )

        def read(self, prompt: str = PLAIN_PROMPT) -> str:
            ansi_code = self._prompt_ansi() if self._prompt_ansi else ANSI_PROMPT
            return self._session.prompt(format_prompt(prompt, ansi_code))

else:  # pragma: no cover

    class GigaCompleter:  # type: ignore[no-redef]
        def __init__(self, *args, **kwargs):
            raise ImportError("prompt_toolkit не установлен")


def _is_tty() -> bool:
    try:
        return bool(sys.stdin and sys.stdin.isatty())
    except Exception:
        return False


def build_console_input(
    workdir: Path,
    history_file: Path,
    command_names: Callable[[], Iterable[str]],
    ui,
    prompt_ansi: Optional[Callable[[], str]] = None,
) -> ConsoleInput:
    """Создаёт prompt_toolkit-ввод (только в реальном терминале), иначе fallback."""
    if HAS_PROMPT_TOOLKIT and _is_tty():
        try:
            return PromptToolkitConsoleInput(workdir, history_file, command_names, prompt_ansi=prompt_ansi)
        except Exception:
            pass
    return PlainConsoleInput(ui)


class InterruptWatcher:
    """Ловит нажатие Esc во время генерации ответа (Windows, только реальный терминал)."""

    def __init__(self) -> None:
        self.cancelled = threading.Event()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def __enter__(self) -> "InterruptWatcher":
        if _can_watch_keys():
            self._thread = threading.Thread(target=self._watch, name="giga-esc-watcher", daemon=True)
            self._thread.start()
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=0.5)
        return False

    def _watch(self) -> None:
        while not self._stop.is_set():
            try:
                if _esc_pressed():
                    self.cancelled.set()
                    return
            except Exception:
                return
            time.sleep(0.03)


def _can_watch_keys() -> bool:
    if os.name != "nt":
        return False
    try:
        return bool(sys.stdin and sys.stdin.isatty())
    except Exception:
        return False


def _esc_pressed() -> bool:
    import msvcrt

    if not msvcrt.kbhit():
        return False
    return msvcrt.getwch() == "\x1b"
