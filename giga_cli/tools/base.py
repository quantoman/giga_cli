"""Базовые абстракции инструментов агента и реестр инструментов."""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from ..security import SecretMasker


class Tool(ABC):
    """Инструмент, доступный модели (OpenAI function calling)."""

    name: str = ""
    description: str = ""
    parameters: dict = {}

    def spec(self) -> dict:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    @abstractmethod
    def run(self, **kwargs) -> str:
        """Выполнить инструмент и вернуть текстовый результат для модели."""


class ToolRegistry:
    """Реестр инструментов: спеки для модели + безопасное исполнение по имени."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def unregister(self, name: str) -> None:
        self._tools.pop(name, None)

    def names(self) -> list[str]:
        return list(self._tools)

    def get(self, name: str) -> Optional[Tool]:
        return self._tools.get(name)

    def specs(self) -> list[dict]:
        return [tool.spec() for tool in self._tools.values()]

    def execute(self, name: str, args: dict, masker: SecretMasker) -> str:
        tool = self.get(name)
        if tool is None:
            return f"❌ неизвестный инструмент: {name}"
        try:
            return tool.run(**args)
        except TypeError as e:
            return f"❌ неверные аргументы для {name}: {e}"
        except Exception as e:
            return f"❌ ошибка инструмента {name}: {masker.mask(str(e))}"
