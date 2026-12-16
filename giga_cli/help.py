"""Текст справки /help."""
from __future__ import annotations

HELP_TEXT = """## Giga CLI — справка

### Навигация и сессия
- `/help` — справка
- `/exit`, `/quit` — выход
- `/clear` — очистить историю
- `/reset` — полный сброс
- `/compact` — сжать контекст (модель суммаризирует)
- `/new` — новая сессия
- `/export [файл]` — экспорт диалога в markdown
- `/import <файл>` — импорт диалога (md/json)

### Модели
- `/model` — текущая модель
- `/model list` — доступные модели
- `/model <имя>` — выбрать модель (сохраняется в конфиг)

### Режимы и разрешения
- `/mode` — текущий режим
- `/mode ask|full-auto|read-only` — выбрать режим
- `/mode plan [on/off]` — режим планирования
- `/mode lang ru|en` — язык
- `/plan [on|off]` — включить/выключить планирование
- `/read-only` — режим только чтение
- `/full-auto` — полный автомат
- `/permissions` — правила allow/deny/ask
- `/permissions allow|deny|remove <шаблон>` — редактировать правила
- `/permissions reset` — сбросить правила к дефолтам
- `/permissions edit` — подсказка по редактированию

### Контекст
- `/add <файл>` — добавить файл в контекст
- `/add <папка>` или `/add .` — добавить папку (с учётом .gitignore/.gigaignore)
- `/rm <путь>` — убрать из контекста
- `/context` — что сейчас в контексте
- `/grep <шаблон> [путь]` — поиск по проекту

### Diff и правки
- `/diff [файл]` — изменения за сессию
- `/revert [файл]` — откат последней правки (по шагу)
- `/restore <файл>` — восстановить к началу сессии (из снапшота)

### Запуск
- `/run <команда> [&]` — выполнить shell-команду
- `/test [фильтр]` — тесты проекта
- `/lint` — линтер проекта
- `/fmt` — форматтер проекта

### Git / GitHub
- `/git status|diff|log|branch|commit|push` — git-команды
- `/github [pr list|pr create|issue ...]` — GitHub через gh

### Окружение
- `/doctor` — диагностика
- `/update` — проверка обновлений на PyPI и установка через pip
- `/config` — показать конфиг
- `/theme [list|auto|dark|light]` — тема TUI
- `/font` — подсказка про шрифт терминала
- `/keybindings [edit]` — горячие клавиши
- `/lang ru|en` — язык
- `/bug` — баг-репорт с логами
- `/feedback <текст>` — фидбек

### Сессии
- `/session` — токены/₽/время
- `/session list` — список сессий
- `/session load <id>` — загрузить сессию
- `/session delete <id>` — удалить сессию

### Фон
- `/jobs` — фоновые задачи
- `/kill <n>` — убить фоновую задачу

### Проект
- `.giga/config.toml` — локальный конфиг проекта (переопределяет ~/.giga/config.toml)
- `.giga/rules/*.md` — правила проекта (подмешиваются в системный промпт)
- `.giga/prompts/*.md` — шаблоны промптов · `/prompt [имя] [доп. текст]` · `/prompts` — список
- `.giga/hooks/*` — хуки: `before_edit`, `after_edit`, `before_command`, `after_command`, `on_error`
- `.giga/commit_template.txt` — шаблон сообщения коммита

### Мультимодальность
- путь к изображению в сообщении (`screenshot.png`) — прикрепляется к запросу, если модель vision (`/model list`)
- `read_file` для `.pdf` — извлечение текста (нужен `pdftotext` или `pip install pypdf`)
- аудио/видео не анализируются; для кадров/дорожки используй `ffmpeg`

### MCP
- `~/.giga/mcp.json` и `.giga/mcp.json` — серверы MCP (`mcpServers`: `command`, `args`, `env`, `timeout`)
- `/mcp` — список MCP-серверов и статус
- `/mcp tools` — список MCP-инструментов
- `/mcp reload` — переподключить серверы

### Горячие клавиши
- `Enter` — отправить
- `Alt+Enter` — перенос строки в многострочном вводе
- `↑/↓` — история ввода (хранится в ~/.giga/history.txt)
- `Tab` — автодополнение /-команд и путей
- `Ctrl+K` — очистить строку ввода
- `Ctrl+L` — перерисовать экран
- `Ctrl+R` — reverse-search по истории
- `Ctrl+C` — прервать генерацию / выйти из ввода
- `Ctrl+D` — выход (EOF)
- `Esc` — прервать генерацию ответа (Windows)

### Инструменты
- `list_dir`, `read_file`, `write_file`, `patch_file`, `grep`, `run_command`
- git/gh/ruff — если установлены (см. /doctor)
"""
