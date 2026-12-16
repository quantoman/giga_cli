"""MCP-клиент: stdio JSON-RPC 2.0, адаптеры инструментов и менеджер серверов."""
from __future__ import annotations

import json
import os
import queue
import re
import subprocess
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from .constants import VERSION
from .tools.base import Tool

if TYPE_CHECKING:  # pragma: no cover
    from .session import Session

PROTOCOL_VERSION = "2024-11-05"


class MCPError(Exception):
    """Ошибка MCP-протокола/сервера."""


@dataclass
class MCPServerConfig:
    name: str
    command: str
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    cwd: Optional[str] = None
    timeout: float = 20.0
    enabled: bool = True


class MCPServerClient:
    """Синхронный клиент одного MCP-сервера через stdio (newline-delimited JSON-RPC)."""

    def __init__(self, config: MCPServerConfig, cwd: Optional[Path] = None, session: Optional["Session"] = None):
        self.config = config
        self.cwd = Path(config.cwd) if config.cwd else (Path(cwd) if cwd else None)
        self.session = session
        self.proc: Optional[subprocess.Popen] = None
        self.tools_cache: list[dict] = []
        self._queue: "queue.Queue[dict]" = queue.Queue()
        self._reader: Optional[threading.Thread] = None
        self._next_id = 0

    @property
    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def start(self) -> None:
        env = os.environ.copy()
        env.update(self.config.env)
        self.proc = subprocess.Popen(
            [self.config.command, *self.config.args],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="replace",
            cwd=str(self.cwd) if self.cwd else None,
            env=env,
        )
        self._reader = threading.Thread(target=self._read_loop, name=f"mcp-{self.config.name}", daemon=True)
        self._reader.start()
        self._request(
            "initialize",
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "giga-cli", "version": VERSION},
            },
        )
        self._notify("notifications/initialized")
        self.tools_cache = self.list_tools()

    def _read_loop(self) -> None:
        try:
            assert self.proc is not None and self.proc.stdout is not None
            for line in self.proc.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    message = json.loads(line)
                except Exception:
                    continue
                if isinstance(message, dict):
                    self._queue.put(message)
        except Exception:
            pass
        finally:
            self._queue.put({"_eof": True})

    def _send(self, message: dict) -> None:
        if not self.proc or not self.proc.stdin:
            raise MCPError("сервер не запущен")
        self.proc.stdin.write(json.dumps(message, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def _notify(self, method: str, params: Optional[dict] = None) -> None:
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        self._send(message)

    def _request(self, method: str, params: Optional[dict] = None) -> dict:
        if not self.alive:
            raise MCPError("сервер не запущен")
        self._next_id += 1
        request_id = self._next_id
        message = {"jsonrpc": "2.0", "id": request_id, "method": method}
        if params is not None:
            message["params"] = params
        try:
            self._send(message)
        except Exception as e:
            raise MCPError(f"ошибка записи: {e}")
        return self._wait_response(request_id, method)

    def _wait_response(self, request_id: int, method: str) -> dict:
        deadline = time.time() + self.config.timeout
        while True:
            remaining = deadline - time.time()
            if remaining <= 0:
                raise MCPError(f"таймаут ответа на {method}")
            try:
                message = self._queue.get(timeout=remaining)
            except queue.Empty:
                raise MCPError(f"таймаут ответа на {method}")
            if message.get("_eof"):
                raise MCPError("сервер закрыл соединение")
            if message.get("id") != request_id:
                continue
            if "error" in message:
                error = message["error"]
                text = error.get("message", str(error)) if isinstance(error, dict) else str(error)
                raise MCPError(text)
            result = message.get("result")
            return result if isinstance(result, dict) else {}

    def list_tools(self) -> list[dict]:
        tools: list[dict] = []
        cursor: Optional[str] = None
        while True:
            params = {"cursor": cursor} if cursor else None
            result = self._request("tools/list", params)
            batch = result.get("tools", [])
            if isinstance(batch, list):
                tools.extend(t for t in batch if isinstance(t, dict))
            cursor = result.get("nextCursor")
            if not cursor:
                break
        return tools

    def call_tool(self, name: str, arguments: dict) -> dict:
        result = self._request("tools/call", {"name": name, "arguments": arguments or {}})
        return result if isinstance(result, dict) else {"content": [{"type": "text", "text": str(result)}]}

    def close(self) -> None:
        proc = self.proc
        self.proc = None
        if proc is None:
            return
        try:
            if proc.stdin:
                proc.stdin.close()
        except Exception:
            pass
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except Exception:
                    proc.kill()
        except Exception:
            pass


def extract_tool_text(result: dict) -> str:
    """Превращает content MCP-ответа в текст для модели."""
    if not isinstance(result, dict):
        return str(result)
    parts: list[str] = []
    content = result.get("content")
    if isinstance(content, list):
        for item in content:
            if not isinstance(item, dict):
                parts.append(str(item))
                continue
            item_type = item.get("type")
            if item_type == "text":
                parts.append(str(item.get("text", "")))
            elif item_type == "image":
                parts.append("[image]")
            elif item_type == "resource":
                parts.append(str(item.get("resource", item)))
            else:
                parts.append(json.dumps(item, ensure_ascii=False))
    if not parts and "structuredContent" in result:
        parts.append(json.dumps(result["structuredContent"], ensure_ascii=False))
    text = "\n".join(p for p in parts if p).strip()
    if result.get("isError"):
        text = f"❌ MCP-ошибка: {text or 'ошибка'}"
    return text[:20000] or "✅ выполнено (пустой ответ)"


def _safe_name(value: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_-]", "_", value) or "tool"


class MCPToolAdapter(Tool):
    """Инструмент MCP, зарегистрированный в общем ToolRegistry под именем mcp__<server>__<tool>."""

    def __init__(self, client: MCPServerClient, server_name: str, tool_def: dict):
        self.client = client
        self.server_name = server_name
        self.original_name = str(tool_def.get("name", ""))
        self.name = f"mcp__{_safe_name(server_name)}__{_safe_name(self.original_name)}"
        description = tool_def.get("description") or self.original_name
        self.description = f"[MCP:{server_name}] {description}"
        schema = tool_def.get("inputSchema") or tool_def.get("input_schema")
        self.parameters = schema if isinstance(schema, dict) else {"type": "object", "properties": {}}

    def run(self, **kwargs) -> str:
        try:
            result = self.client.call_tool(self.original_name, kwargs)
            return extract_tool_text(result)
        except Exception as e:
            return f"❌ ошибка MCP {self.server_name}/{self.original_name}: {e}"


class MCPManager:
    """Загружает ~/.giga/mcp.json и <workdir>/.giga/mcp.json, поднимает серверы, отдаёт адаптеры."""

    def __init__(self, workdir: Path, config_dir: Path, session: Optional["Session"] = None):
        self.workdir = Path(workdir)
        self.config_dir = Path(config_dir)
        self.session = session
        self.servers: dict[str, MCPServerConfig] = {}
        self.clients: dict[str, MCPServerClient] = {}
        self.adapters: list[MCPToolAdapter] = []
        self.errors: list[str] = []

    def config_paths(self) -> list[Path]:
        paths = [self.config_dir / "mcp.json", self.workdir / ".giga" / "mcp.json"]
        result: list[Path] = []
        seen: set[str] = set()
        for path in paths:
            try:
                key = str(path.resolve())
            except Exception:
                key = str(path)
            if key not in seen:
                seen.add(key)
                result.append(path)
        return result

    def load_servers(self) -> dict[str, MCPServerConfig]:
        merged: dict[str, dict] = {}
        self.errors = []
        for path in self.config_paths():
            if not path.exists():
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except Exception as e:
                self.errors.append(f"{path}: {e}")
                continue
            if not isinstance(data, dict):
                continue
            section = data.get("mcpServers") or data.get("servers") or {}
            if not isinstance(section, dict):
                continue
            for name, cfg in section.items():
                if isinstance(cfg, dict):
                    merged[name] = {**merged.get(name, {}), **cfg}

        self.servers = {}
        for name, cfg in merged.items():
            command = cfg.get("command")
            if not command:
                self.errors.append(f"{name}: не указан command")
                continue
            self.servers[name] = MCPServerConfig(
                name=str(name),
                command=str(command),
                args=[str(a) for a in (cfg.get("args") or [])],
                env={str(k): str(v) for k, v in (cfg.get("env") or {}).items()},
                cwd=str(cfg["cwd"]) if cfg.get("cwd") else None,
                timeout=float(cfg.get("timeout", 20.0)),
                enabled=bool(cfg.get("enabled", True)),
            )
        return self.servers

    def connect_all(self) -> list[MCPToolAdapter]:
        self.close_all()
        self.load_servers()
        self.adapters = []
        for name, cfg in self.servers.items():
            if not cfg.enabled:
                continue
            client = MCPServerClient(cfg, cwd=self.workdir, session=self.session)
            try:
                client.start()
            except Exception as e:
                message = f"MCP-сервер {name}: {e}"
                self.errors.append(message)
                client.close()
                self._log("mcp_error", message)
                continue
            self.clients[name] = client
            for tool_def in client.tools_cache:
                if isinstance(tool_def, dict) and tool_def.get("name"):
                    self.adapters.append(MCPToolAdapter(client, name, tool_def))
        self._log("mcp", f"серверов={len(self.clients)} инструментов={len(self.adapters)}")
        return self.adapters

    def close_all(self) -> None:
        for client in list(self.clients.values()):
            try:
                client.close()
            except Exception:
                pass
        self.clients = {}
        self.adapters = []

    def _log(self, event: str, detail: str) -> None:
        if self.session is not None:
            try:
                self.session.log_event(event, detail)
            except Exception:
                pass
