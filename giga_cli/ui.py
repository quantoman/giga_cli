"""Текстовый интерфейс (rich): баннер, панели, таблицы, подтверждения."""
from __future__ import annotations

import json
from typing import Optional, Sequence

from rich import box
from rich.console import Console, Group
from rich.live import Live
from rich.markdown import Markdown
from rich.panel import Panel
from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text

from .constants import VERSION
from .i18n import normalize_lang, translate
from .security import SecretMasker
from .selector import Choice, Selector, build_selector
from .themes import get_theme


class _AnswerLive(Live):
    """Live-вывод ответа: спиннер стирается, а финальная рамка остаётся на экране."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, transient=True, **kwargs)
        self.answer_shown = False

    def show_answer(self, renderable) -> None:
        self.transient = False
        self.answer_shown = True
        self.update(renderable)

    def stop(self) -> None:
        super().stop()
        if not self.console.is_terminal and self.answer_shown:
            self.console.print()


class UI:
    """Единая точка вывода и ввода для CLI."""

    def __init__(
        self,
        console: Optional[Console] = None,
        masker: Optional[SecretMasker] = None,
        selector: Optional[Selector] = None,
        lang: str = "ru",
    ):
        self.console = console or Console()
        self.masker = masker or SecretMasker()
        self.theme = get_theme("auto")
        self.lang = normalize_lang(lang)
        self.selector = selector or build_selector(self)

    # --- язык и тема ---
    def set_language(self, lang: str) -> None:
        self.lang = normalize_lang(lang)

    def tr(self, key: str, **kwargs) -> str:
        return translate(self.lang, key, **kwargs)

    def apply_theme(self, name: str) -> None:
        self.theme = get_theme(name)

    def prompt_markup(self) -> str:
        return f"[{self.theme.prompt_rich}]you ▸ [/]"

    def prompt_ansi(self) -> str:
        return f"\x1b[{self.theme.prompt_ansi}myou ▸ \x1b[0m"

    # --- ввод и выбор ---
    def select(self, prompt: str, options: Sequence[Choice], default: Optional[str] = None) -> Optional[str]:
        return self.selector.select(prompt, options, default=default)

    def confirm(
        self,
        prompt: str,
        default: bool = False,
        yes_label: Optional[str] = None,
        no_label: Optional[str] = None,
    ) -> bool:
        options = [
            Choice("yes", yes_label or self.tr("confirm_yes")),
            Choice("no", no_label or self.tr("confirm_no")),
        ]
        chosen = self.selector.select(prompt, options, default="yes" if default else "no")
        return chosen == "yes"

    def input(self, prompt: str) -> str:
        return self.console.input(prompt)

    def password(self, prompt: str) -> str:
        """Скрытый ввод (например, API-ключ не отображается на экране)."""
        return self.console.input(prompt, password=True)

    # --- базовый вывод ---
    def print(self, *args, **kwargs) -> None:
        self.console.print(*args, **kwargs)

    def error(self, message: str) -> None:
        self.console.print(f"[red]{message}[/]")

    def warn(self, message: str) -> None:
        self.console.print(f"[yellow]{message}[/]")

    def clear(self) -> None:
        self.console.clear()

    def spinner(self, text: Optional[str] = None) -> Spinner:
        return Spinner("dots", text=text or self.tr("thinking"), style="cyan")

    def make_live(self, spinner: Spinner) -> _AnswerLive:
        return _AnswerLive(spinner, console=self.console, refresh_per_second=15)

    def progress(self, text: str) -> Group:
        return Group(Markdown(text))

    def answer_panel(self, text: str, subtitle: str = "") -> Panel:
        color = self.theme.answer_color
        return Panel(
            Markdown(text),
            title=f"[bold {color}]{self.tr('title_giga')}[/]",
            subtitle=subtitle or None,
            border_style=color,
            padding=(1, 2),
        )

    def answer_live(self, text: str, tokens: int, tps: float, elapsed: float) -> Panel:
        live_stats = self.tr("live_stats", tokens=tokens, tps=tps, elapsed=elapsed)
        return self.answer_panel(text, subtitle=f"[dim]{live_stats}[/]")

    # --- элементы чата ---
    def question(self, text: str) -> None:
        color = self.theme.question_color
        self.console.print(Panel(text, title=f"[bold {color}]{self.tr('title_you')}[/]", border_style=color, padding=(1, 2)))

    def answer_stats(self, stats: str, context: str = "") -> None:
        self.console.print(f"  📊 {stats}")
        if context:
            self.console.print(f"  [dim]{context}[/]")
        self.console.print()

    def answer(self, text: str, stats: str, context: str = "") -> None:
        self.console.print()
        self.console.print(self.answer_panel(text))
        self.answer_stats(stats, context)

    def plan_panel(self, text: str) -> None:
        color = self.theme.plan_color
        self.console.print(Panel(text, title=f"[bold {color}]{self.tr('title_plan')}[/]", border_style=color))

    def show_help(self, help_text: str) -> None:
        color = self.theme.answer_color
        self.console.print(Panel(Markdown(help_text), title=f"[bold {color}]/help[/]", border_style=color, padding=(1, 2)))

    def banner(self, config, workdir) -> None:
        color = self.theme.answer_color
        plan_state = self.tr("on") if config.plan_mode else self.tr("off")
        self.console.print(Panel(
            Text(self.tr("banner_warning_text"), style="bold bright_yellow", justify="center"),
            title=f"[bold white on red] {self.tr('banner_warning_title')} [/]",
            border_style="bold red",
            box=box.HEAVY,
            padding=(1, 2),
        ))
        self.console.print(Panel.fit(
            f"[bold {color}]Giga CLI[/]  v{VERSION}  ·  {config.model}\n"
            f"📁 {self.tr('banner_workspace')}: {workdir}\n"
            f"🔒 {self.tr('banner_mode')}: {config.mode}   🌐 {self.tr('banner_lang')}: {config.lang}   "
            f"🎨 {self.tr('banner_theme')}: {config.theme}   🧠 {self.tr('banner_plan')}: {plan_state}\n"
            f"{self.tr('banner_hint')}",
            border_style=color,
        ))

    def tool_call(self, name: str, args: dict) -> None:
        safe = {k: (v if k != "content" else f"<{self.tr('chars_short', n=len(v))}>") for k, v in args.items()}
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
