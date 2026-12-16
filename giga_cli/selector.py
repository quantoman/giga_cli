"""Интерактивный выбор из списка стрелками + Enter (prompt_toolkit) с fallback."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, Optional, Sequence

if TYPE_CHECKING:  # pragma: no cover
    from .ui import UI


@dataclass(frozen=True)
class Choice:
    value: str
    label: str


class Selector(ABC):
    """Абстракция выбора одного варианта из списка."""

    @abstractmethod
    def select(self, prompt: str, options: Sequence[Choice], default: Optional[str] = None) -> Optional[str]:
        """Вернуть value выбранного пункта (None — отмена)."""


class PlainSelector(Selector):
    """Fallback: нумерованный список; в не-терминале возвращает выбор по умолчанию."""

    def __init__(self, ui: "UI"):
        self.ui = ui

    def select(self, prompt: str, options: Sequence[Choice], default: Optional[str] = None) -> Optional[str]:
        if not options:
            return None
        self.ui.print(prompt)
        for index, option in enumerate(options, 1):
            mark = " *" if option.value == default else ""
            self.ui.print(f"  {index}. {option.label}{mark}")
        try:
            if not getattr(self.ui.console, "is_terminal", False):
                return default
        except Exception:
            return default
        try:
            raw = self.ui.input(self.ui.tr("select_number_prompt")).strip()
        except (EOFError, KeyboardInterrupt, OSError):
            return None
        if not raw:
            return default
        if raw.isdigit():
            index = int(raw) - 1
            return options[index].value if 0 <= index < len(options) else None
        for option in options:
            if raw in (option.value, option.label):
                return option.value
        return None


class PromptToolkitSelector(Selector):
    """Список с навигацией ↑/↓ и подтверждением Enter (inline-приложение prompt_toolkit)."""

    def __init__(self, fallback: Optional[Selector] = None):
        self.fallback = fallback

    def select(self, prompt: str, options: Sequence[Choice], default: Optional[str] = None) -> Optional[str]:
        if not options:
            return None
        try:
            from prompt_toolkit.application import Application
            from prompt_toolkit.formatted_text import FormattedText
            from prompt_toolkit.key_binding import KeyBindings
            from prompt_toolkit.layout import Layout
            from prompt_toolkit.layout.containers import Window
            from prompt_toolkit.layout.controls import FormattedTextControl
            from prompt_toolkit.styles import Style

            selected = next((i for i, o in enumerate(options) if o.value == default), 0)

            def render():
                lines = [("class:title", f"{prompt}\n")]
                for i, option in enumerate(options):
                    if i == selected:
                        lines.append(("class:selected", f"  ▶ {option.label}\n"))
                    else:
                        lines.append(("class:normal", f"    {option.label}\n"))
                return FormattedText(lines)

            kb = KeyBindings()

            @kb.add("up")
            def _up(event):
                nonlocal selected
                selected = (selected - 1) % len(options)

            @kb.add("down")
            def _down(event):
                nonlocal selected
                selected = (selected + 1) % len(options)

            @kb.add("enter")
            def _enter(event):
                event.app.exit(result=options[selected].value)

            @kb.add("escape")
            @kb.add("c-c")
            def _cancel(event):
                event.app.exit(result=None)

            application = Application(
                layout=Layout(Window(FormattedTextControl(render, focusable=True, show_cursor=False))),
                key_bindings=kb,
                style=Style.from_dict({"title": "bold", "selected": "reverse", "normal": ""}),
                full_screen=False,
                erase_when_done=True,
            )
            return application.run()
        except Exception:
            if self.fallback is not None:
                return self.fallback.select(prompt, options, default)
            return None


def build_selector(ui: "UI") -> Selector:
    fallback = PlainSelector(ui)
    try:
        import prompt_toolkit  # noqa: F401
        is_terminal = bool(ui.console.is_terminal)
        is_tty = bool(__import__("sys").stdin and __import__("sys").stdin.isatty())
        if is_terminal and is_tty:
            return PromptToolkitSelector(fallback=fallback)
    except Exception:
        pass
    return fallback
