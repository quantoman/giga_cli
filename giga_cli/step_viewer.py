"""Интерактивный просмотр свёрнутых шагов агента (prompt_toolkit)."""
from __future__ import annotations

import shutil
import textwrap


def _terminal_rows() -> int:
    return max(6, shutil.get_terminal_size((100, 30)).lines - 1)


def _terminal_width() -> int:
    return max(40, shutil.get_terminal_size((100, 30)).columns - 2)


def _wrap(text: str, width: int) -> list[str]:
    if not text:
        return [""]
    return textwrap.wrap(text, width=max(10, width), replace_whitespace=False, drop_whitespace=False) or [""]


def browse_steps(ui, steps) -> bool:
    """Открывает список шагов: ↑/↓ — выбор, Enter — раскрыть/свернуть, Esc — закрыть."""
    if not steps:
        return False
    try:
        from prompt_toolkit.application import Application
        from prompt_toolkit.formatted_text import FormattedText
        from prompt_toolkit.key_binding import KeyBindings
        from prompt_toolkit.layout import Layout
        from prompt_toolkit.layout.containers import Window
        from prompt_toolkit.layout.controls import FormattedTextControl
        from prompt_toolkit.styles import Style
    except Exception:
        return False

    expanded = [False] * len(steps)
    selected = len(steps) - 1
    scroll = 0

    def build() -> tuple[list[tuple[str, str]], dict[int, int]]:
        width = _terminal_width()
        lines: list[tuple[str, str]] = [("class:hint", ui.tr("steps_viewer_hint"))]
        positions: dict[int, int] = {}
        for i, step in enumerate(steps):
            title = ui.step_line(step, expanded=expanded[i])
            if len(title) > width:
                title = title[: width - 1] + "…"
            style = "class:selected" if i == selected else "class:normal"
            positions[i] = len(lines)
            lines.append((style, title))
            if expanded[i]:
                for kind, text in ui.step_detail_lines(step):
                    if kind == "label":
                        lines.append(("class:label", "    " + text))
                    else:
                        style_name = "class:result" if kind == "result" else "class:detail"
                        for chunk in _wrap(text, width - 8):
                            lines.append((style_name, "      " + chunk))
                lines.append(("", ""))
        return lines, positions

    def clamp_scroll() -> None:
        nonlocal scroll
        lines, _ = build()
        scroll = max(0, min(scroll, max(0, len(lines) - _terminal_rows())))

    def ensure_visible() -> None:
        nonlocal scroll
        lines, positions = build()
        visible = _terminal_rows()
        pos = positions[selected]
        if pos < scroll:
            scroll = pos
        elif pos >= scroll + visible:
            scroll = pos - visible + 1
        clamp_scroll()

    def render():
        lines, _ = build()
        visible = _terminal_rows()
        clamp_scroll()
        return FormattedText(lines[scroll: scroll + visible])

    kb = KeyBindings()

    @kb.add("up")
    @kb.add("k")
    def _up(event):
        nonlocal selected
        selected = max(0, selected - 1)
        ensure_visible()

    @kb.add("down")
    @kb.add("j")
    def _down(event):
        nonlocal selected
        selected = min(len(steps) - 1, selected + 1)
        ensure_visible()

    @kb.add("enter")
    @kb.add("space")
    def _toggle(event):
        expanded[selected] = not expanded[selected]
        ensure_visible()

    @kb.add("pageup")
    def _pageup(event):
        nonlocal scroll
        scroll = max(0, scroll - (_terminal_rows() - 1))

    @kb.add("pagedown")
    def _pagedown(event):
        nonlocal scroll
        scroll += _terminal_rows() - 1
        clamp_scroll()

    @kb.add("escape")
    @kb.add("q")
    @kb.add("c-c")
    def _close(event):
        event.app.exit()

    application = Application(
        layout=Layout(Window(FormattedTextControl(render, focusable=True, show_cursor=False))),
        key_bindings=kb,
        style=Style.from_dict(
            {
                "hint": "fg:#888888",
                "normal": "",
                "selected": "reverse bold",
                "label": "bold",
                "detail": "fg:#aaaaaa",
                "result": "",
            }
        ),
        full_screen=True,
    )
    try:
        application.run()
        return True
    except Exception:
        return False
