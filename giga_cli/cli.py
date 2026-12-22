"""Точка входа Giga CLI: разбор аргументов и запуск приложения."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional

from .app import GigaApp
from .config import ConfigStore
from .ui import UI
from .utils import configure_utf8_stdio


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="giga", description="Giga CLI — консольный агент на GigaChat")
    parser.add_argument("task", nargs="?", default=None, help="задача одной строкой (non-interactive)")
    parser.add_argument("--workdir", default=None)
    parser.add_argument("--full-auto", action="store_true")
    parser.add_argument("--read-only", action="store_true")
    parser.add_argument("--plan", action="store_true")
    parser.add_argument("--lang", default=None)
    parser.add_argument("--api", action="store_true", help="удалить старый API-ключ из .env и запросить новый")
    return parser


def main(argv: Optional[list[str]] = None) -> None:
    configure_utf8_stdio()
    args = build_parser().parse_args(argv)
    ui = UI()
    store = ConfigStore()
    workdir = Path(args.workdir).resolve() if args.workdir else Path.cwd()
    workdir.mkdir(parents=True, exist_ok=True)
    # глобальный конфиг + локальный .giga/config.toml рабочей папки
    config = store.load(warn=ui.warn, workdir=workdir)

    # CLI-флаги применяются ПОСЛЕ конфига, чтобы флаг не перетирался сохранённым mode
    if args.full_auto:
        config.mode = "full-auto"
    if args.read_only:
        config.mode = "read-only"
    if args.plan:
        config.plan_mode = True
    if args.lang:
        config.lang = args.lang

    app = GigaApp(config=config, store=store, workdir=workdir, ui=ui, reset_api_key=args.api)
    app.session.log_event("start", f"mode={config.mode} plan={config.plan_mode} workdir={workdir}")

    try:
        if args.task:
            sys.exit(app.run_task(args.task))
        app.run_interactive()
    finally:
        app.close()
