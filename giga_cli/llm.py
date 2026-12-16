"""Клиент GigaChat: обёртка над OpenAI-совместимым API."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv, set_key
from openai import OpenAI

from .constants import BASE_URL, DEFAULT_CONFIG_DIR, DEFAULT_MODEL, PROJECT_DIR
from .ui import UI


class ApiKeyStorage:
    """Чтение, сохранение и сброс API-ключа GigaChat в окружении и .env-файлах."""

    KEY = "GIGACHAT_API_KEY"

    def __init__(self, env_dir: Optional[Path] = None):
        if env_dir is not None:
            self.env_file = Path(env_dir) / ".env"
            self._file_candidates = [self.env_file]
        else:
            self.env_file = DEFAULT_CONFIG_DIR / ".env"
            self._file_candidates = [PROJECT_DIR / ".env", Path.cwd() / ".env", self.env_file]
        self._env_dir = env_dir

    def load(self) -> str:
        """Загружает .env-файлы в процесс и возвращает ключ из окружения."""
        if self._env_dir is not None:
            load_dotenv(self.env_file)
        else:
            load_dotenv(PROJECT_DIR / ".env")
            load_dotenv()
            load_dotenv(self.env_file)
        return os.environ.get(self.KEY) or ""

    def clear(self) -> list[Path]:
        """Удаляет старый ключ из окружения и всех известных .env-файлов."""
        os.environ.pop(self.KEY, None)
        cleared: list[Path] = []
        for path in self._file_candidates:
            if self._remove_key_from_file(path):
                cleared.append(path)
        return cleared

    def save(self, key: str) -> None:
        """Сохраняет новый ключ в пользовательский .env и переменную окружения."""
        self.env_file.parent.mkdir(parents=True, exist_ok=True)
        set_key(str(self.env_file), self.KEY, key)
        os.environ[self.KEY] = key

    def _remove_key_from_file(self, path: Path) -> bool:
        if not path.is_file():
            return False
        try:
            lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        except OSError:
            return False
        pattern = re.compile(rf"^\s*(?:export\s+)?{re.escape(self.KEY)}\s*=")
        kept = [line for line in lines if not pattern.match(line)]
        if len(kept) == len(lines):
            return False
        with path.open("w", encoding="utf-8", newline="") as handle:
            handle.write("".join(kept))
        return True


class GigaLLM:
    """Тонкая обёртка над OpenAI-совместимым клиентом GigaChat."""

    def __init__(self, client: OpenAI, model: str = DEFAULT_MODEL):
        self._client = client
        self.model = model

    def stream_chat(self, messages: list, tools: list):
        """Потоковый запрос с инструментами (возвращает итератор чанков)."""
        return self._client.chat.completions.create(
            model=self.model,
            messages=messages,
            tools=tools,
            tool_choice="auto",
            max_tokens=2500,
            temperature=0.5,
            top_p=0.95,
            extra_body={"provider": {"sort": "price"}},
            stream=True,
        )

    def complete(
        self,
        messages: list,
        max_tokens: int = 900,
        temperature: float = 0.3,
        stream: bool = False,
    ) -> str:
        """Обычный (не потоковый) запрос; возвращает текст ответа."""
        response = self._client.chat.completions.create(
            model=self.model,
            messages=messages,
            max_tokens=max_tokens,
            temperature=temperature,
            stream=stream,
        )
        return response.choices[0].message.content or ""


def build_llm(ui: UI, env_dir: Optional[Path] = None, reset_key: bool = False) -> GigaLLM:
    """Создаёт клиент: ключ из окружения/.env или спрашивает при первом запуске.

    Ключ пользователя сохраняется в ~/.giga/.env (не в исходниках пакета).
    В dev-режиме также читаются .env в папке проекта и текущей папке.
    При reset_key=True старый ключ удаляется из окружения и .env и запрашивается новый.
    """
    storage = ApiKeyStorage(env_dir)
    if reset_key:
        storage.clear()
        ui.print(ui.tr("api_reset"))
        key = ""
    else:
        key = storage.load()
    if not key:
        key = ui.password(ui.tr("api_prompt")).strip()
        if key:
            storage.save(key)
            ui.print(ui.tr("key_saved", file=storage.env_file))
        else:
            ui.error(ui.tr("key_empty"))
            sys.exit(1)
    return GigaLLM(OpenAI(api_key=key, base_url=BASE_URL), DEFAULT_MODEL)
