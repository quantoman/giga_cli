"""Тексты справки /help (ru/en)."""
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
- `/steps [N|all]` — свёрнутый список шагов агента: `/steps` — раскрыть в интерактивном списке, `/steps N` — подробности шага

### Модели
- `/model` — текущая модель / меню выбора
- `/model list` — доступные модели
- `/model <имя>` — выбрать модель (сохраняется в конфиг)

### Режимы и разрешения
- `/mode` — текущий режим / меню выбора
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
- `/theme [list|auto|dark|light]` — тема TUI / меню выбора
- `/font` — подсказка про шрифт терминала
- `/keybindings [edit]` — горячие клавиши
- `/lang ru|en` — язык / меню выбора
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
- `~/.giga_cli/giga.md` — глобальная конституция пользователя, всегда подключается к системному промпту · `/constitution [setup|show]`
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

HELP_TEXT_EN = """## Giga CLI — help

### Navigation and session
- `/help` — help
- `/exit`, `/quit` — exit
- `/clear` — clear history
- `/reset` — full reset
- `/compact` — compact context (the model summarizes it)
- `/new` — new session
- `/export [file]` — export dialogue to markdown
- `/import <file>` — import dialogue (md/json)
- `/steps [N|all]` — collapsed list of agent steps: `/steps` opens the interactive list, `/steps N` shows step details

### Models
- `/model` — current model / selection menu
- `/model list` — available models
- `/model <name>` — select model (saved to config)

### Modes and permissions
- `/mode` — current mode / selection menu
- `/mode ask|full-auto|read-only` — select mode
- `/mode plan [on/off]` — planning mode
- `/mode lang ru|en` — language
- `/plan [on|off]` — enable/disable planning
- `/read-only` — read-only mode
- `/full-auto` — full auto mode
- `/permissions` — allow/deny/ask rules
- `/permissions allow|deny|remove <pattern>` — edit rules
- `/permissions reset` — reset rules to defaults
- `/permissions edit` — editing help

### Context
- `/add <file>` — add a file to context
- `/add <dir>` or `/add .` — add a directory (respects .gitignore/.gigaignore)
- `/rm <path>` — remove from context
- `/context` — what is in context now
- `/grep <pattern> [path]` — search the project

### Diff and edits
- `/diff [file]` — session changes
- `/revert [file]` — undo the last edit (step by step)
- `/restore <file>` — restore to the start of the session (from snapshot)

### Execution
- `/run <command> [&]` — run a shell command
- `/test [filter]` — project tests
- `/lint` — project linter
- `/fmt` — project formatter

### Git / GitHub
- `/git status|diff|log|branch|commit|push` — git commands
- `/github [pr list|pr create|issue ...]` — GitHub via gh

### Environment
- `/doctor` — diagnostics
- `/update` — check PyPI updates and install via pip
- `/config` — show config
- `/theme [list|auto|dark|light]` — TUI theme / selection menu
- `/font` — terminal font note
- `/keybindings [edit]` — keybindings
- `/lang ru|en` — language / selection menu
- `/bug` — bug report with logs
- `/feedback <text>` — feedback

### Sessions
- `/session` — tokens/cost/time
- `/session list` — saved sessions
- `/session load <id>` — load a session
- `/session delete <id>` — delete a session

### Background
- `/jobs` — background jobs
- `/kill <n>` — stop a background job

### Project
- `~/.giga_cli/giga.md` — global user constitution, always attached to the system prompt · `/constitution [setup|show]`
- `.giga/config.toml` — local project config (overrides ~/.giga/config.toml)
- `.giga/rules/*.md` — project rules (injected into the system prompt)
- `.giga/prompts/*.md` — prompt templates · `/prompt [name] [extra text]` · `/prompts` — list
- `.giga/hooks/*` — hooks: `before_edit`, `after_edit`, `before_command`, `after_command`, `on_error`
- `.giga/commit_template.txt` — commit message template

### Multimodality
- an image path in a message (`screenshot.png`) is attached if the model supports vision (`/model list`)
- `read_file` for `.pdf` extracts text (requires `pdftotext` or `pip install pypdf`)
- audio/video are not analysed directly; use `ffmpeg` for frames/tracks

### MCP
- `~/.giga/mcp.json` and `.giga/mcp.json` — MCP servers (`mcpServers`: `command`, `args`, `env`, `timeout`)
- `/mcp` — MCP servers and status
- `/mcp tools` — MCP tools
- `/mcp reload` — reconnect servers

### Keybindings
- `Enter` — send
- `Alt+Enter` — newline in multiline input
- `↑/↓` — input history (stored in ~/.giga/history.txt)
- `Tab` — autocomplete slash commands and paths
- `Ctrl+K` — clear input line
- `Ctrl+L` — redraw screen
- `Ctrl+R` — reverse-search in history
- `Ctrl+C` — interrupt generation / leave input
- `Ctrl+D` — exit (EOF)
- `Esc` — interrupt agent response (Windows)

### Tools
- `list_dir`, `read_file`, `write_file`, `patch_file`, `grep`, `run_command`
- git/gh/ruff — if installed (see /doctor)
"""
