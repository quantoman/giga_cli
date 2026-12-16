"""Клиент GigaChat: обёртка над OpenAI-совместимым API."""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv, set_key
from openai import OpenAI

from .constants import BASE_URL, DEFAULT_CONFIG_DIR, DEFAULT_MODEL, PROJECT_DIR
from .ui import UI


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


def build_llm(ui: UI, env_dir: Optional[Path] = None) -> GigaLLM:
    """Создаёт клиент: ключ из окружения/.env или спрашивает при первом запуске.

    Ключ пользователя сохраняется в ~/.giga/.env (не в исходниках пакета).
    В dev-режиме также читаются .env в папке проекта и текущей папке.
    """
    if env_dir is not None:
        env_file = Path(env_dir) / ".env"
        load_dotenv(env_file)
    else:
        env_file = DEFAULT_CONFIG_DIR / ".env"
        load_dotenv(PROJECT_DIR / ".env")
        load_dotenv()
        load_dotenv(env_file)
    key = os.environ.get("GIGACHAT_API_KEY") or os.environ.get("API_KEY") or ""
    if not key:
        key = ui.input("Введите ваш API ключ GigaChat: ").strip()
        if key:
            env_file.parent.mkdir(parents=True, exist_ok=True)
            set_key(str(env_file), "GIGACHAT_API_KEY", key)
            os.environ["GIGACHAT_API_KEY"] = key
            ui.print(f"✅ ключ сохранён в {env_file}\n")
        else:
            ui.error("❌ ключ не может быть пустым")
            sys.exit(1)
    return GigaLLM(OpenAI(api_key=key, base_url=BASE_URL), DEFAULT_MODEL)
