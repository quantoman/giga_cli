"""Базовые классы slash-команд и реестр команд."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class CommandResult:
    """Результат выполнения команды: заменить историю, выйти из цикла или отправить промпт агенту."""

    history: Optional[list] = None
    should_exit: bool = False
    prompt: Optional[str] = None


class Command(ABC):
    """Slash-команда: имя, алиасы и метод execute(app, history, args)."""

    name: str = ""
    aliases: tuple[str, ...] = ()

    def matches(self, name: str) -> bool:
        return name == self.name or name in self.aliases

    @abstractmethod
    def execute(self, app, history: list, args: str) -> CommandResult:
        """Выполнить команду. app — экземпляр GigaApp."""


class CommandRegistry:
    """Хранит команды по имени и алиасам."""

    def __init__(self) -> None:
        self._commands: dict[str, Command] = {}

    def register(self, command: Command) -> None:
        self._commands[command.name] = command
        for alias in command.aliases:
            self._commands[alias] = command

    def get(self, name: str) -> Optional[Command]:
        return self._commands.get(name)

    def names(self) -> list[str]:
        return sorted(set(self._commands))
