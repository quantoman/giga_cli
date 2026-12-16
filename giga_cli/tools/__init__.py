"""Пакет инструментов агента."""
from __future__ import annotations

from typing import TYPE_CHECKING

from .base import Tool, ToolRegistry
from .files import GrepTool, ListDirTool, PatchFileTool, ReadFileTool, WriteFileTool
from .shell import CommandRunner, RunCommandTool

if TYPE_CHECKING:
    from ..config import Config
    from ..hooks import HookManager
    from ..security import Approver, PathGuard
    from ..session import Session


def build_tool_registry(
    guard: "PathGuard",
    config: "Config",
    session: "Session",
    approver: "Approver",
    runner: CommandRunner,
    hooks: "HookManager | None" = None,
) -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(ListDirTool(guard))
    registry.register(ReadFileTool(guard))
    registry.register(WriteFileTool(guard, config, session, approver, hooks=hooks))
    registry.register(PatchFileTool(guard, config, session, approver, hooks=hooks))
    registry.register(GrepTool(guard))
    registry.register(RunCommandTool(runner))
    return registry


__all__ = [
    "Tool",
    "ToolRegistry",
    "ListDirTool",
    "ReadFileTool",
    "WriteFileTool",
    "PatchFileTool",
    "GrepTool",
    "CommandRunner",
    "RunCommandTool",
    "build_tool_registry",
]
