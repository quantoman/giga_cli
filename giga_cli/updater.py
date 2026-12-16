"""Проверка обновлений CLI: сравнение версий и запрос последней версии на PyPI."""
from __future__ import annotations

import json
import re
import urllib.request
from typing import Optional

PACKAGE_NAME = "giga-cli"


def version_tuple(version: str) -> tuple[int, ...]:
    """Числовая часть версии: '0.4.10' → (0, 4, 10)."""
    numbers = [int(x) for x in re.findall(r"\d+", version or "")[:3]]
    while len(numbers) < 3:
        numbers.append(0)
    return tuple(numbers)


def is_newer(latest: Optional[str], current: str) -> bool:
    if not latest:
        return False
    return version_tuple(latest) > version_tuple(current)


class PyPIReleaseChecker:
    """Возвращает последнюю опубликованную версию пакета с PyPI (или None при ошибке)."""

    def __init__(self, package: str = PACKAGE_NAME, timeout: float = 5.0):
        self.package = package
        self.timeout = timeout
        self.url = f"https://pypi.org/pypi/{package}/json"

    def latest_version(self) -> Optional[str]:
        try:
            with urllib.request.urlopen(self.url, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
            version = payload.get("info", {}).get("version")
            return str(version) if version else None
        except Exception:
            return None
