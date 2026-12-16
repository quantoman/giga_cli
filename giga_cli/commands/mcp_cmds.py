"""Команда /mcp: статус MCP-серверов, список инструментов и переподключение."""
from __future__ import annotations

from .base import Command, CommandResult


class MCPCommand(Command):
    """/mcp — серверы MCP; /mcp tools — инструменты; /mcp reload — переподключить."""

    name = "/mcp"

    def execute(self, app, history, args):
        sub = args.strip().lower()
        ui = app.ui
        manager = app.mcp

        if sub in ("reload", "connect"):
            adapters = app.reload_mcp()
            ui.print(f"✅ MCP: серверов {len(manager.clients)}, инструментов {len(adapters)}")
            for error in manager.errors:
                ui.print(f"⚠️ {error}")
            return CommandResult()

        rows = []
        for name, cfg in manager.servers.items():
            client = manager.clients.get(name)
            if client is not None and client.alive:
                status = "✅ подключён"
            elif any(name in error for error in manager.errors):
                status = "❌ ошибка"
            elif not cfg.enabled:
                status = "— выключен"
            else:
                status = "— не подключён"
            count = len(client.tools_cache) if client is not None else 0
            command = " ".join([cfg.command, *cfg.args])[:60]
            rows.append((name, status, str(count), command))
        if rows:
            ui.console.print(ui.table("MCP-серверы", ["Имя", "Статус", "Инструментов", "Команда"], rows))
        else:
            ui.print("📭 MCP-серверы не настроены (~/.giga/mcp.json или .giga/mcp.json)")

        adapters = manager.adapters
        if adapters and (sub in ("tools", "list") or not rows):
            tool_rows = [(adapter.name, adapter.description[:70]) for adapter in adapters]
            ui.console.print(ui.table("MCP-инструменты", ["Имя", "Описание"], tool_rows))

        for error in manager.errors:
            ui.print(f"⚠️ {error}")
        return CommandResult()
