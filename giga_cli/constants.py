"""Константы Giga CLI."""
from __future__ import annotations

from pathlib import Path

APP_NAME = "giga"
VERSION = "0.6.15"

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PACKAGE_DIR.parent

BASE_URL = "https://foundation-models.api.cloud.ru/v1"
DEFAULT_MODEL = "GigaChat/GigaChat-4-708B-A41"
DEFAULT_CONFIG_DIR = Path.home() / ".giga"
USER_DIR_NAME = ".giga_cli"
CONSTITUTION_FILENAME = "giga.md"

DEFAULT_CONFIG_TOML = '''# Giga CLI — глобальный конфиг (см. «Фичи giga_cli.md», раздел 4)
model = "GigaChat/GigaChat-4-708B-A41"
lang = "ru"                  # язык интерфейса и ответов: ru | en
theme = "auto"               # тема TUI: auto | dark | light
mode = "ask"                 # ask | full-auto | read-only
format_on_edit = true
lint_on_edit = true
max_tokens_per_session = 1000000
budget_rub_per_session = 50.0
timeout_command_sec = 120
rate_rub_per_1k_tokens = 0.0  # тариф GigaChat: заполните, чтобы /session считал ₽
constitution_prompted = false  # спрашивать ли giga.md при первом запуске

protected_files = [".env", "LICENSE", "migrations/"]

[permissions]
allow = ["ls", "cat", "grep", "git status", "git diff", "git log", "python --version", "pip list"]
deny  = ["rm -rf /", "rd /s /q", "format", "Remove-Item -Recurse", "del /f /s", "shutdown", "diskpart"]

[network]
outbound_allow = ["foundation-models.api.cloud.ru", "github.com", "registry.npmjs.org"]

[commands]
"deploy" = "запусти pytest, потом git push, потом /run health-check"
'''

KNOWN_MODELS = {
    "GigaChat/GigaChat-4-708B-A41": {"vision": True, "desc": "основная (прототип)"},
    "GigaChat/GigaChat-2": {"vision": False, "desc": "легаси"},
    "GigaChat/GigaChat-Pro": {"vision": False, "desc": "если доступна у провайдера"},
}

# Жёсткий чёрный список — запрет ВСЕГДА, даже в --full-auto (раздел 14, Windows-first)
COMMAND_BLACKLIST = [
    r"rm\s+-rf\s+/", r"rm\s+-fr\s+/", r"rm\s+-r\s+/", r"rm\s+/", r":\(\)",
    r"rd\s+/s", r"rmdir\s+/s", r"format\s+", r"diskpart", r"mkfs", r"shutdown",
    r"Remove-Item(\s|\.)+-Recurse", r"del\s+/f\s+/s", r"del\s+/s\s+/f",
    r"cipher\s+/w", r"bcdedit", r"taskkill\s+/f\s+/im\s+explorer",
    r"Remove-Item\s+.*-Force", r"Clear-RecycleBin", r"wsl\s+--shutdown",
    r"del\s+/[fsq]", r"rmdir\s+/s\s+/q", r"cipher\s+/w",
]

PROTECTED_FILES_DEFAULT = [".env", "LICENSE", "migrations/"]
PERM_ALLOW_DEFAULT = ["ls", "cat", "grep", "git status", "git diff", "git log", "python --version", "pip list"]
PERM_DENY_DEFAULT = ["rm -rf /", "rd /s /q", "format", "Remove-Item -Recurse", "del /f /s", "shutdown", "diskpart"]
OUTBOUND_ALLOW_DEFAULT = ["foundation-models.api.cloud.ru", "github.com", "registry.npmjs.org"]

# Секреты, которые маскируются в логах/промптах/выводе
SECRET_ENV_NAMES = ("GIGACHAT_API_KEY", "API_KEY", "GH_TOKEN", "GL_TOKEN", "TOKEN", "SECRET")

# Каталоги, которые никогда не индексируются поиском и /add .
IGNORE_DEFAULTS = (
    ".git", "__pycache__", "node_modules", ".venv", "venv", ".idea",
    "dist", "build", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".eggs",
)
