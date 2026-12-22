"""Пакет slash-команд и сборка реестра."""
from __future__ import annotations

from .base import Command, CommandRegistry, CommandResult
from .dev_cmds import FmtCommand, GitCommand, GithubCommand, LintCommand, RunCommand, TestCommand
from .file_cmds import AddCommand, ContextCommand, DiffCommand, GrepCommand, RestoreCommand, RevertCommand, RmCommand
from .mcp_cmds import MCPCommand
from .meta_cmds import BUILTIN_META_COMMANDS
from .project_cmds import PromptCommand
from .session_cmds import JobsCommand, KillCommand, SessionCommand, StepsCommand


def build_command_registry() -> CommandRegistry:
    registry = CommandRegistry()
    for command in BUILTIN_META_COMMANDS:
        registry.register(command)
    for command in (
        SessionCommand(),
        AddCommand(),
        RmCommand(),
        ContextCommand(),
        GrepCommand(),
        DiffCommand(),
        RevertCommand(),
        RestoreCommand(),
        RunCommand(),
        TestCommand(),
        LintCommand(),
        FmtCommand(),
        GitCommand(),
        GithubCommand(),
        JobsCommand(),
        KillCommand(),
        StepsCommand(),
        PromptCommand(),
        MCPCommand(),
    ):
        registry.register(command)
    return registry


__all__ = ["Command", "CommandRegistry", "CommandResult", "build_command_registry"]
