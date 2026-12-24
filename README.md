# Giga CLI

[![CI](https://github.com/quantoman/giga_cli/actions/workflows/ci.yml/badge.svg)](https://github.com/quantoman/giga_cli/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/quantoman/giga_cli)](https://github.com/quantoman/giga_cli/releases)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/)
[![PyPI](https://img.shields.io/badge/PyPI-soon-lightgrey)](https://pypi.org/project/giga-cli/)

Консольный AI-агент на базе **GigaChat (Sber)**: работает с файловой системой, выполняет команды, точечно правит код, читает PDF и изображения, ведёт диалог на русском языке.

---

## Оглавление

- [Возможности](#возможности)
- [Требования](#требования)
- [Установка](#установка)
- [Если команда giga не найдена (PATH)](#если-команда-giga-не-найдена-path)
- [API-ключ и первый запуск](#api-ключ-и-первый-запуск)
- [Запуск и флаги](#запуск-и-флаги)
- [Команды](#команды)
- [Проектный слой](#проектный-слой)
- [MCP](#mcp)
- [Мультимодальность](#мультимодальность)
- [Безопасность](#безопасность)
- [Разработка](#разработка)
- [Структура репозитория](#структура-репозитория)
- [Публикация](#публикация)

---

## Возможности

| Блок | Что умеет |
|---|---|
| Агент | Диалог с моделью, потоковый вывод, вызов инструментов по function calling, свёрнутые шаги (`/steps`) |
| Инструменты | `list_dir`, `read_file`, `write_file`, `patch_file`, `grep`, `run_command` |
| Безопасность | Пути только внутри рабочей папки, чёрный список команд, `protected_files`, маскирование секретов |
| Режимы | `ask`, `full-auto`, `read-only`, `plan`, `--workdir`, `--lang` |
| Сессии | Логи, снапшоты, `/diff`, `/revert`, `/restore`, `/export`, `/import`, `/session` |
| Консоль | История ввода (`↑/↓`, `Ctrl+R`), `Tab`-автодополнение, `Alt+Enter`, `Ctrl+K`, `Ctrl+L`, `Esc` — прервать ответ |
| Проектный слой | `~/.giga/giga.md` (глобальная конституция), `.giga/config.toml`, `.giga/rules/*.md`, `.giga/prompts/*.md`, `.giga/hooks/`, `.giga/commit_template.txt` |
| Расширения | MCP-серверы (`~/.giga/mcp.json`, `.giga/mcp.json`), хуки на события, кастомные команды |
| Мультимодальность | Изображения для vision-моделей, извлечение текста из PDF |
| Настройки | Темы TUI, права команд `allow/ask/deny`, `/doctor`, `/update` |

---

## Требования

- Python **3.10+**
- API-ключ GigaChat (Cloud.ru / Foundation Models)

---

## Установка

Из PyPI (после публикации):

```bash
pip install giga-cli
```

Локально из исходников:

```bash
git clone https://github.com/quantoman/giga_cli.git
cd giga_cli
pip install -e .
```

---

## Если команда `giga` не найдена (PATH)

Если после установки терминал пишет `giga: command not found` / `«giga» не распознан как имя командлета`, значит папка со скриптом `giga` (или `giga.exe`) не попадает в `PATH`. Обычно она лежит в `Scripts` (Windows) или `bin` (macOS/Linux) вашего Python-окружения.

Сначала проверьте, куда pip поставил скрипт:

```bash
python -m pip show -f giga-cli     # покажет Location; скрипт — в Scripts/ или bin/ этого окружения
```

**Windows (PowerShell)** — добавить папку `Scripts` вашего Python в пользовательский `PATH`:

```powershell
$gigaScripts = python -c "import sysconfig; print(sysconfig.get_path('scripts'))"
[Environment]::SetEnvironmentVariable(
  "Path",
  [Environment]::GetEnvironmentVariable("Path", "User") + ";$gigaScripts",
  "User"
)
```

Если использовали venv, Python — это `venv\Scripts\python.exe`, и его `Scripts` также нужно добавить в `PATH` (или активировать venv перед запуском: `.\venv\Scripts\Activate.ps1`). После изменения `PATH` откройте новый терминал и проверьте `giga --version` (либо `giga --help`).

**macOS/Linux** — добавить `bin` текущего Python в `PATH` (например, в `~/.zshrc`, `~/.bashrc` или `~/.profile`):

```bash
export PATH="$(python -c "import sysconfig; print(sysconfig.get_path('scripts'))"):$PATH"
```

Затем `source ~/.zshrc` (или `~/.bashrc`) и проверьте `giga --version`.

**Быстрый обходной путь без изменения `PATH`** — запуск модулем (работает всегда, если пакет установлен в окружение):

```bash
python -m giga_cli
```

Если pip установил пакет в пользовательскую схему (Windows: `%APPDATA%\Python\Python3xx\Scripts`, Linux/macOS: `~/.local/bin`), добавьте именно эту папку — её путь покажет `python -m pip show -f giga-cli`. После правки `PATH` обязательно перезапустите терминал.

---

## API-ключ и первый запуск

Ключ **не хранится в исходниках пакета**. При первом запуске CLI спросит его и сохранит в `~/.giga/.env`
(на Windows — `C:\Users\<пользователь>\.giga\.env`).

```bash
giga
# Введите ваш API ключ GigaChat: ••••••••
# ✅ ключ сохранён в C:\Users\<пользователь>\.giga\.env
```

Альтернативы:

- переменная окружения `GIGACHAT_API_KEY`;
- файл `.env` в папке проекта (читается в dev-режиме; он в `.gitignore`).

Пример `.env` — см. [`.env.example`](.env.example).

---

## Запуск и флаги

```bash
giga                                    # интерактивный режим, рабочая папка = cwd
giga --workdir D:\proj                  # другая рабочая папка
giga --full-auto                        # правки и команды без подтверждений
giga --read-only                        # только чтение и безопасные команды
giga --plan "сделай X"                  # план → выполнение
giga "напиши тесты для utils.py"        # одна задача, ответ в stdout (код возврата 0/1)
giga --lang en                          # язык интерфейса/ответов
giga --api                              # удалить старый API-ключ из .env и запросить новый
python -m giga_cli                      # запуск модулем
```

| Флаг | Назначение |
|---|---|
| `--workdir PATH` | рабочая папка (по умолчанию текущая) |
| `--full-auto` | не спрашивать подтверждений |
| `--read-only` | запретить запись и команды вне allow-списка |
| `--plan` | сначала составить план, потом выполнять |
| `--lang ru\|en` | язык ответов |
| `--api` | удалить старый `GIGACHAT_API_KEY` из окружения и `.env`, запросить и сохранить новый |
| `task` | одиночная задача (non-interactive) |

---

## Команды

Полная справка — `/help` в чате.

| Группа | Команды |
|---|---|
| Сессия | `/help`, `/exit`, `/quit`, `/clear`, `/reset`, `/new`, `/compact`, `/export`, `/import`, `/steps [N\|all]`, `/constitution [setup\|show]` |
| Модели | `/model`, `/model list`, `/model <имя>` |
| Режимы | `/mode`, `/plan [on\|off]`, `/read-only`, `/full-auto`, `/lang ru\|en` |
| Права | `/permissions`, `/permissions allow\|deny\|remove <шаблон>`, `/permissions reset`, `/permissions edit` |
| Контекст | `/add <путь>`, `/add .`, `/rm <путь>`, `/context`, `/grep <шаблон> [путь]` |
| Diff/правки | `/diff [файл]`, `/revert [файл]`, `/restore <файл>` |
| Запуск | `/run <команда> [&]`, `/test [фильтр]`, `/lint`, `/fmt` |
| Git/GitHub | `/git status\|diff\|log\|branch\|commit\|push`, `/github [pr list\|pr create\|issue ...]` |
| Окружение | `/doctor`, `/update`, `/config`, `/theme [list\|auto\|dark\|light]`, `/keybindings`, `/font`, `/bug`, `/feedback` |
| Проект | `/prompt [имя] [доп. текст]`, `/prompts`, `/mcp [tools\|reload]`, `/jobs`, `/kill <n>` |

---

## Проектный слой

```
<проект>/
├── GIGA.md                  # инструкции проекта (или AGENTS.md)
└── .giga/
    ├── config.toml          # локальный конфиг (переопределяет ~/.giga/config.toml)
    ├── rules/*.md           # правила проекта для системного промпта
    ├── prompts/*.md         # шаблоны промптов: /prompt <имя>
    ├── hooks/               # before_edit, after_edit, before_command, after_command, on_error
    ├── commit_template.txt  # шаблон коммита ({session_id})
    └── mcp.json             # MCP-серверы
```

**Локальный конфиг** (`.giga/config.toml`) переопределяет глобальный `~/.giga/config.toml`:

```toml
model = "GigaChat/GigaChat-4-708B-A41"
lang = "ru"
theme = "auto"
mode = "ask"
timeout_command_sec = 120
protected_files = [".env", "LICENSE", "migrations/"]

[permissions]
allow = ["ls", "git status"]
deny = ["rm -rf /"]
```

**Правила** `.giga/rules/code-style.md` подмешиваются в системный промпт вместе с `GIGA.md`.

**Шаблон задачи** `.giga/prompts/security.md`;

```text
Проверь проект на захардкоженные ключи и небезопасные места.
```

вызов: `/prompt security` или `/prompt security дополнительно проверь .env`.

**Хук** `.giga/hooks/before_edit.py` — JSON на stdin → JSON-решение на stdout:

```python
import json, sys
data = json.load(sys.stdin)
if data.get("path", "").endswith(".lock"):
    print(json.dumps({"decision": "deny", "reason": "lock-файлы менять нельзя"}))
else:
    print(json.dumps({"decision": "allow"}))
```

**Шаблон коммита** `.giga/commit_template.txt`:

```text
feat(scope): {session_id}
```

---

## MCP

MCP-серверы задаются в `~/.giga/mcp.json` (глобально) и `<проект>/.giga/mcp.json` (локально):

```json
{
  "mcpServers": {
    "filesystem": {
      "command": "npx",
      "args": ["-y", "@modelcontextprotocol/server-filesystem", "C:\\project"],
      "env": {},
      "timeout": 20
    }
  }
}
```

Инструменты сервера автоматически регистрируются у модели как `mcp__<сервер>__<инструмент>`.
Команды: `/mcp` — статус, `/mcp tools` — инструменты, `/mcp reload` — переподключить.

---

## Мультимодальность

- Укажи путь к изображению прямо в сообщении (`screenshot.png` или `"мой скриншот.png"`):
  оно прикрепится к запросу, если выбранная модель поддерживает vision (`/model list`).
  Для моделей без vision агент честно предупредит и передаст только текст.
- `read_file` для `.pdf` извлекает текст через `pdftotext` (poppler) или `pypdf`/`PyPDF2`.
- Аудио/видео напрямую не анализируются — используй `ffmpeg` для извлечения кадров/дорожки.

---

## Безопасность

- Инструменты работают только внутри рабочей папки (`PathGuard`).
- Жёсткий чёрный список опасных команд (`rm -rf /`, `format`, `Remove-Item -Recurse` и т.п.) — запрет всегда, даже в `--full-auto`.
- Права команд: `allow` / `ask` / `deny` из конфига; чёрный список отключить нельзя.
- `protected_files` (по умолчанию `.env`, `LICENSE`, `migrations/`) — правка запрещена даже в full-auto.
- Секреты из окружения маскируются в логах и выводе.
- Ключ API хранится только в `~/.giga/.env` (вне исходников и дистрибутивов).

---

## Разработка

```bash
pip install -e ".[dev]"
python -m unittest discover -s tests -v
python -m build          # wheel и sdist в dist/
```

Тесты не требуют сети и API-ключа (используются mock-клиент и фейковый MCP-сервер).

---

## Структура репозитория

```
giga_cli/
├── giga_cli/
│   ├── cli.py            # точка входа (argparse → GigaApp)
│   ├── app.py            # приложение: интерактивный цикл, one-shot, MCP
│   ├── agent.py          # цикл «модель ↔ инструменты»
│   ├── llm.py            # OpenAI-совместимый клиент GigaChat
│   ├── config.py         # Config, ConfigStore (TOML)
│   ├── security.py       # PathGuard, CommandPolicy, SecretMasker, Approver
│   ├── session.py        # сессия, снапшоты, логи, экспорт/импорт
│   ├── project.py        # rules, prompts, commit template
│   ├── hooks.py          # хуки событий
│   ├── mcp.py            # MCP-клиент (stdio JSON-RPC)
│   ├── multimodal.py     # изображения для vision-моделей
│   ├── documents.py      # извлечение текста из PDF
│   ├── input_ux.py       # prompt_toolkit: история, Tab, клавиши, Esc
│   ├── themes.py         # темы TUI
│   ├── ui.py             # вывод rich
│   ├── tools/            # list_dir, read_file, write_file, patch_file, grep, run_command
│   └── commands/         # slash-команды (meta, session, file, dev, project, mcp)
├── tests/                # unittest-тесты
├── pyproject.toml
├── README.md
├── .env.example
├── .gitignore
└── MANIFEST.in
```

---

## Публикация

Релиз публикуется в PyPI автоматически: при создании GitHub Release срабатывает workflow `.github/workflows/publish.yml` (Trusted Publishing).
