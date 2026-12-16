# Giga CLI

Консольный AI-агент на базе GigaChat (Sber): работает с файлами, выполняет команды, редактирует код и ведёт диалог на русском языке.

## Возможности

- диалог с моделью в терминале с потоковым выводом и вызовом инструментов;
- инструменты: `list_dir`, `read_file`, `write_file`, `patch_file`, `grep`, `run_command` (таймауты, фоновые задачи);
- безопасность: ограничение путей рабочей папкой, чёрный список опасных команд, `protected_files`, маскирование секретов;
- режимы: `ask` (подтверждения), `full-auto`, `read-only`, `plan`, `--workdir`, `--lang`;
- сессии: логи, снапшоты, `/diff`, `/revert`, `/restore`, `/export`, `/import`, `/session list|load|delete`;
- консольный UX: история ввода (`↑/↓`, `Ctrl+R`), автодополнение команд и путей (`Tab`), `Alt+Enter`, `Ctrl+K`, `Ctrl+L`, `Esc` — прервать ответ;
- проектный слой: `.giga/config.toml`, `.giga/rules/*.md`, `.giga/prompts/*.md`, `.giga/commit_template.txt`, хуки `.giga/hooks/`;
- MCP-серверы через `~/.giga/mcp.json` и `.giga/mcp.json`;
- мультимодальность: изображения для vision-моделей, чтение PDF;
- более 40 slash-команд (`/help` в чате).

## Установка

Из PyPI (после публикации):

```bash
pip install giga-cli
```

Локально из исходников:

```bash
pip install -e .
```

## API-ключ

Ключ не хранится в исходниках пакета. При первом запуске CLI спросит его и сохранит в `~/.giga/.env` (на Windows — `C:\Users\<пользователь>\.giga\.env`). Также можно заранее задать переменную окружения `GIGACHAT_API_KEY` или `API_KEY`.

```bash
giga
# Введите ваш API ключ GigaChat: ...
```

## Запуск

```bash
giga                                    # интерактивный режим, рабочая папка = cwd
giga --workdir D:\proj                  # другая рабочая папка
giga --full-auto                        # без подтверждений
giga --read-only                        # только чтение и безопасные команды
giga --plan "сделай X"                  # план → выполнение
giga "напиши тесты для utils.py"        # одна задача, ответ в stdout (код возврата 0/1)
python -m giga_cli                      # запуск модулем
python giga_cli/giga.py                 # запуск обёрткой из папки проекта
```

Для запуска из корня репозитория на Windows также есть лаунчеры `giga.bat` / `giga.ps1` в родительской папке.

## Полезные команды

- `/help` — полная справка;
- `/model`, `/mode`, `/plan`, `/permissions allow|deny|remove|reset`;
- `/add`, `/rm`, `/context`, `/grep`, `/diff`, `/revert`, `/restore`;
- `/run`, `/test`, `/lint`, `/fmt`, `/git`, `/github`;
- `/compact`, `/export`, `/import`, `/session`, `/new`, `/reset`;
- `/doctor`, `/update`, `/theme`, `/lang`, `/prompt`, `/mcp`, `/jobs`, `/kill`.

## Проектный слой

```
<проект>/
├── GIGA.md                 # инструкции проекта (или AGENTS.md)
└── .giga/
    ├── config.toml         # локальный конфиг (переопределяет ~/.giga/config.toml)
    ├── rules/*.md          # правила проекта для системного промпта
    ├── prompts/*.md        # шаблоны промптов: /prompt <имя>
    ├── hooks/              # before_edit, after_edit, before_command, after_command, on_error
    ├── commit_template.txt # шаблон сообщения коммита ({session_id})
    └── mcp.json            # MCP-серверы
```

Хуки — исполняемые скрипты (`.py`, `.ps1`, `.sh`, `.bat`), получают JSON на stdin и возвращают JSON-решение на stdout, например `{"decision": "deny", "reason": "нельзя"}`.

MCP-серверы описываются так:

```json
{
  "mcpServers": {
    "filesystem": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-filesystem", "C:\\project"],
      "timeout": 20
    }
  }
}
```

## Разработка

```bash
pip install -e ".[dev]"
python -m unittest discover -s tests -v
python -m build          # wheel и sdist в dist/
```

Структура пакета: `giga_cli/cli.py` (точка входа), `app.py` (приложение), `agent.py`, `llm.py`, `session.py`, `security.py`, `config.py`, `project.py`, `hooks.py`, `mcp.py`, `multimodal.py`, `documents.py`, `themes.py`, `input_ux.py`, `tools/`, `commands/`.
