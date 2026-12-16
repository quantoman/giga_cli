"""Темы оформления TUI: палитры для rich-панелей и подсказки ввода."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ThemeSpec:
    name: str
    description: str
    question_color: str
    answer_color: str
    plan_color: str
    prompt_ansi: str
    prompt_rich: str


THEMES: dict[str, ThemeSpec] = {
    "auto": ThemeSpec(
        name="auto",
        description="как в терминале",
        question_color="green",
        answer_color="cyan",
        plan_color="yellow",
        prompt_ansi="1;32",
        prompt_rich="bold green",
    ),
    "dark": ThemeSpec(
        name="dark",
        description="тёмная",
        question_color="bright_green",
        answer_color="bright_cyan",
        plan_color="bright_yellow",
        prompt_ansi="1;92",
        prompt_rich="bold bright_green",
    ),
    "light": ThemeSpec(
        name="light",
        description="светлая",
        question_color="dark_green",
        answer_color="blue",
        plan_color="dark_orange",
        prompt_ansi="1;34",
        prompt_rich="bold dark_green",
    ),
}

DEFAULT_THEME = "auto"


def get_theme(name: str) -> ThemeSpec:
    return THEMES.get((name or "").strip().lower(), THEMES[DEFAULT_THEME])
