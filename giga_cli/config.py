"""Конфигурация Giga CLI: dataclass Config и хранилище ConfigStore (TOML)."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

try:
    import tomllib
except ImportError:  # pragma: no cover - Python < 3.11
    tomllib = None

from .constants import (
    CONSTITUTION_FILENAME,
    DEFAULT_CONFIG_DIR,
    DEFAULT_MODEL,
    OUTBOUND_ALLOW_DEFAULT,
    PERM_ALLOW_DEFAULT,
    PERM_DENY_DEFAULT,
    PROTECTED_FILES_DEFAULT,
    USER_DIR_NAME,
)


@dataclass
class Config:
    """Настройки CLI и проекта (в памяти + сохранение в config.toml)."""

    model: str = DEFAULT_MODEL
    lang: str = "ru"
    theme: str = "auto"  # auto | dark | light
    mode: str = "ask"  # ask | full-auto | read-only
    plan_mode: bool = False
    format_on_edit: bool = True
    lint_on_edit: bool = True
    max_tokens_per_session: int = 1000000
    budget_rub_per_session: float = 50.0
    timeout_command_sec: int = 120
    rate_rub_per_1k_tokens: float = 0.0
    protected_files: list[str] = field(default_factory=lambda: list(PROTECTED_FILES_DEFAULT))
    perm_allow: list[str] = field(default_factory=lambda: list(PERM_ALLOW_DEFAULT))
    perm_deny: list[str] = field(default_factory=lambda: list(PERM_DENY_DEFAULT))
    outbound_allow: list[str] = field(default_factory=lambda: list(OUTBOUND_ALLOW_DEFAULT))
    custom_commands: dict[str, str] = field(default_factory=dict)
    constitution_prompted: bool = False
    config_dir: Path = field(default=DEFAULT_CONFIG_DIR, repr=False, compare=False)

    @property
    def config_file(self) -> Path:
        return Path(self.config_dir) / "config.toml"


class ConfigStore:
    """Загрузка и сохранение Config в ~/.giga/config.toml."""

    def __init__(self, config_dir: Optional[Path] = None):
        self.config_dir = Path(config_dir) if config_dir else DEFAULT_CONFIG_DIR

    @property
    def config_file(self) -> Path:
        return self.config_dir / "config.toml"

    @property
    def sessions_dir(self) -> Path:
        return self.config_dir / "sessions"

    @property
    def reports_dir(self) -> Path:
        return self.config_dir / "reports"

    @property
    def user_dir(self) -> Path:
        return self.config_dir.parent / USER_DIR_NAME

    @property
    def constitution_file(self) -> Path:
        return self.user_dir / CONSTITUTION_FILENAME

    def ensure_dirs(self) -> None:
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.sessions_dir.mkdir(parents=True, exist_ok=True)
        self.reports_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def local_config_path(workdir: Path) -> Path:
        return Path(workdir) / ".giga" / "config.toml"

    def _read_toml(self, path: Path, warn: Optional[Callable[[str], None]]) -> dict:
        if not path.exists():
            return {}
        try:
            text = path.read_text(encoding="utf-8")
            return tomllib.loads(text) if tomllib else _parse_toml_simple(text)
        except Exception as e:
            if warn:
                warn(f"⚠️  конфиг битый ({path}: {e}), использую дефолты")
            return {}

    def load(self, warn: Optional[Callable[[str], None]] = None, workdir: Optional[Path] = None) -> Config:
        self.ensure_dirs()
        cfg = Config(config_dir=self.config_dir)
        raw = self._read_toml(self.config_file, warn)
        if workdir is not None:
            local_file = self.local_config_path(workdir)
            if local_file.exists():
                raw = _deep_merge(raw, self._read_toml(local_file, warn))

        cfg.model = raw.get("model", cfg.model)
        cfg.lang = raw.get("lang", cfg.lang)
        cfg.theme = raw.get("theme", cfg.theme)
        cfg.mode = raw.get("mode", cfg.mode)
        cfg.format_on_edit = bool(raw.get("format_on_edit", cfg.format_on_edit))
        cfg.lint_on_edit = bool(raw.get("lint_on_edit", cfg.lint_on_edit))
        cfg.max_tokens_per_session = int(raw.get("max_tokens_per_session", cfg.max_tokens_per_session))
        cfg.budget_rub_per_session = float(raw.get("budget_rub_per_session", cfg.budget_rub_per_session))
        cfg.timeout_command_sec = int(raw.get("timeout_command_sec", cfg.timeout_command_sec))
        cfg.rate_rub_per_1k_tokens = float(raw.get("rate_rub_per_1k_tokens", cfg.rate_rub_per_1k_tokens))
        cfg.protected_files = list(raw.get("protected_files", cfg.protected_files))
        perms = raw.get("permissions", {}) or {}
        cfg.perm_allow = list(perms.get("allow", cfg.perm_allow))
        cfg.perm_deny = list(perms.get("deny", cfg.perm_deny))
        network = raw.get("network", {}) or {}
        cfg.outbound_allow = list(network.get("outbound_allow", cfg.outbound_allow))
        cfg.custom_commands = dict(raw.get("commands", {}) or {})
        cfg.constitution_prompted = bool(raw.get("constitution_prompted", cfg.constitution_prompted))
        return cfg

    def save(self, cfg: Config) -> None:
        self.ensure_dirs()
        lines = [
            "# Giga CLI — глобальный конфиг (см. «Фичи giga_cli.md», раздел 4)",
            f'model = "{cfg.model}"',
            f'lang = "{cfg.lang}"',
            f'theme = "{cfg.theme}"',
            f'mode = "{cfg.mode}"',
            f"format_on_edit = {str(cfg.format_on_edit).lower()}",
            f"lint_on_edit = {str(cfg.lint_on_edit).lower()}",
            f"max_tokens_per_session = {cfg.max_tokens_per_session}",
            f"budget_rub_per_session = {cfg.budget_rub_per_session}",
            f"timeout_command_sec = {cfg.timeout_command_sec}",
            f"rate_rub_per_1k_tokens = {cfg.rate_rub_per_1k_tokens}",
            f"constitution_prompted = {str(cfg.constitution_prompted).lower()}",
            "protected_files = " + json.dumps(cfg.protected_files, ensure_ascii=False),
            "",
            "[permissions]",
            "allow = " + json.dumps(cfg.perm_allow, ensure_ascii=False),
            "deny  = " + json.dumps(cfg.perm_deny, ensure_ascii=False),
            "",
            "[network]",
            "outbound_allow = " + json.dumps(cfg.outbound_allow, ensure_ascii=False),
            "",
            "[commands]",
        ]
        for key, value in cfg.custom_commands.items():
            lines.append(f'"{key}" = {json.dumps(value, ensure_ascii=False)}')
        self.config_file.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _deep_merge(base: dict, override: dict) -> dict:
    """Рекурсивное слияние словарей: значения из override переопределяют base."""
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _parse_toml_simple(text: str) -> dict:
    """Минимальный парсер плоского TOML без вложенных таблиц (fallback без tomllib)."""
    out: dict = {}
    section = "top"
    for raw in text.splitlines():
        line = raw.split("#")[0].strip()
        if not line:
            continue
        match = re.match(r"^\[(.+)\]$", line)
        if match:
            section = match.group(1).strip()
            out.setdefault(section, {})
            continue
        match = re.match(r'^([A-Za-z0-9_".-]+)\s*=\s*(.+)$', line)
        if match:
            key = match.group(1).strip().strip('"').strip("'")
            val = match.group(2).strip()
            parsed = _toml_val(val)
            if section == "top":
                out[key] = parsed
            else:
                out.setdefault(section, {})[key] = parsed
    return out


def _toml_val(val: str):
    if val.lower() in ("true", "false"):
        return val.lower() == "true"
    try:
        return int(val)
    except ValueError:
        pass
    try:
        return float(val)
    except ValueError:
        pass
    if val.startswith("[") and val.endswith("]"):
        try:
            return json.loads(val.replace("'", '"'))
        except Exception:
            return []
    return val.strip('"').strip("'")
