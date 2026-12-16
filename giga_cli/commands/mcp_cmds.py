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
            ui.print(ui.tr("mcp_reload_done", servers=len(manager.clients), tools=len(adapters)))
            for error in manager.errors:
                ui.print(f"⚠️ {error}")
            return CommandResult()

        rows = []
        for name, cfg in manager.servers.items():
            client = manager.clients.get(name)
            if client is not None and client.alive:
                status = ui.tr("mcp_status_connected")
            elif any(name in error for error in manager.errors):
                status = ui.tr("mcp_status_error")
            elif not cfg.enabled:
                status = ui.tr("mcp_status_disabled")
            else:
                status = ui.tr("mcp_status_not_connected")
            count = len(client.tools_cache) if client is not None else 0
            command = " ".join([cfg.command, *cfg.args])[:60]
            rows.append((name, status, str(count), command))
        if rows:
            ui.console.print(ui.table(
                ui.tr("mcp_servers_title"),
                [ui.tr("mcp_col_name"), ui.tr("mcp_col_status"), ui.tr("mcp_col_tools"), ui.tr("mcp_col_command")],
                rows,
            ))
        else:
            ui.print(ui.tr("mcp_none"))

        adapters = manager.adapters
        if adapters and (sub in ("tools", "list") or not rows):
            tool_rows = [(adapter.name, adapter.description[:70]) for adapter in adapters]
            ui.console.print(ui.table(
                ui.tr("mcp_tools_title"),
                [ui.tr("mcp_tools_col_name"), ui.tr("mcp_tools_col_desc")],
                tool_rows,
            ))

        for error in manager.errors:
            ui.print(f"⚠️ {error}")
        return CommandResult()
