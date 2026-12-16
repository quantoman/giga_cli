"""Текстовый интерфейс (rich): баннер, панели, таблицы, подтверждения."""
from __future__ import annotations

import json
from typing import Optional

from rich.console import Console, Group
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Confirm
from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text

from .constants import VERSION
from .security import SecretMasker
from .themes import get_theme


class UI:
    """Единая точка вывода и ввода для CLI."""

    def __init__(self, console: Optional[Console] = None, masker: Optional[SecretMasker] = None):
        self.console = console or Console()
        self.masker = masker or SecretMasker()
        self.theme = get_theme("auto")

    # --- тема ---
    def apply_theme(self, name: str) -> None:
        self.theme = get_theme(name)

    def prompt_markup(self) -> str:
        return f"[{self.theme.prompt_rich}]you ▸ [/]"

    def prompt_ansi(self) -> str:
        return f"\x1b[{self.theme.prompt_ansi}myou ▸ \x1b[0m"

    # --- базовый ввод/вывод ---
    def print(self, *args, **kwargs) -> None:
        self.console.print(*args, **kwargs)

    def error(self, message: str) -> None:
        self.console.print(f"[red]{message}[/]")

    def warn(self, message: str) -> None:
        self.console.print(f"[yellow]{message}[/]")

    def clear(self) -> None:
        self.console.clear()

    def confirm(self, prompt: str, default: bool = False) -> bool:
        return Confirm.ask(prompt, default=default)

    def input(self, prompt: str) -> str:
        return self.console.input(prompt)

    def password(self, prompt: str) -> str:
        """Скрытый ввод (например, API-ключ не отображается на экране)."""
        return self.console.input(prompt, password=True)

    def spinner(self, text: str = "🧠 думаю…") -> Spinner:
        return Spinner("dots", text=text, style="cyan")

    def make_live(self, spinner: Spinner):
        from rich.live import Live

        return Live(spinner, console=self.console, refresh_per_second=15)

    def progress(self, text: str) -> Group:
        return Group(Markdown(text))

    def answer_live(self, text: str, tokens: int, tps: float, elapsed: float) -> Group:
        return Group(
            Markdown(text),
            Text(f"⚡ {tokens} ток · {tps:.1f} ток/с · {elapsed:.1f}с", style="bold yellow"),
        )

    # --- элементы чата ---
    def question(self, text: str) -> None:
        color = self.theme.question_color
        self.console.print(Panel(text, title=f"[bold {color}]👤 Вы[/]", border_style=color, padding=(1, 2)))

    def answer(self, text: str, stats: str, context: str = "") -> None:
        color = self.theme.answer_color
        self.console.print()
        self.console.print(Panel(Markdown(text), title=f"[bold {color}]🤖 Giga[/]", border_style=color, padding=(1, 2)))
        self.console.print(f"  📊 {stats}")
        if context:
            self.console.print(f"  [dim]{context}[/]")
        self.console.print()

    def plan_panel(self, text: str) -> None:
        color = self.theme.plan_color
        self.console.print(Panel(text, title=f"[bold {color}]📋 План[/]", border_style=color))

    def show_help(self, help_text: str) -> None:
        color = self.theme.answer_color
        self.console.print(Panel(Markdown(help_text), title=f"[bold {color}]/help[/]", border_style=color, padding=(1, 2)))

    def banner(self, config, workdir) -> None:
        color = self.theme.answer_color
        self.console.print(Panel.fit(
            f"[bold {color}]Giga CLI[/]  v{VERSION}  ·  {config.model}\n"
            f"📁 рабочая папка: {workdir}\n"
            f"🔒 режим: {config.mode}   🌐 язык: {config.lang}   🎨 тема: {config.theme}   🧠 план: {'вкл' if config.plan_mode else 'выкл'}\n"
            "/help — справка  ·  /exit — выход  ·  /doctor — диагностика",
            border_style=color,
        ))

    def tool_call(self, name: str, args: dict) -> None:
        safe = {k: (v if k != "content" else f"<{len(v)} симв.>") for k, v in args.items()}
        self.console.print(f"  🔧 [yellow]{name}[/]({json.dumps(safe, ensure_ascii=False)[:300]})")

    def tool_result(self, result: str) -> None:
        masked = self.masker.mask(result)
        self.console.print(f"  📥 [dim]{masked[:200]}{'...' if len(masked) > 200 else ''}[/]\n")

    def table(self, title: str, columns: list[str], rows: list[tuple], header_style: str = "bold cyan") -> Table:
        table = Table(title=title, show_header=True, header_style=header_style)
        for column in columns:
            table.add_column(column)
        for row in rows:
            table.add_row(*[str(cell) for cell in row])
        return table
