"""Мультимодальность: прикрепление изображений к сообщению для vision-моделей."""
from __future__ import annotations

import base64
import mimetypes
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from .constants import KNOWN_MODELS
from .security import PathGuard

if TYPE_CHECKING:  # pragma: no cover
    from .config import Config

IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp")
MAX_IMAGE_BYTES = 5 * 1024 * 1024

_IMAGE_PATH_RE = re.compile(
    r'"([^"]+\.(?:png|jpe?g|webp|gif|bmp))"'
    r"|'([^']+\.(?:png|jpe?g|webp|gif|bmp))'"
    r"|([^\s\"']+\.(?:png|jpe?g|webp|gif|bmp))",
    re.IGNORECASE,
)


def model_supports_vision(model_name: str) -> bool:
    return bool(KNOWN_MODELS.get(model_name, {}).get("vision", False))


@dataclass
class AttachmentResult:
    """Готовый content для сообщения пользователя + загруженные картинки и предупреждения."""

    content: object
    images: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class MultimodalSupport:
    """Находит пути к изображениям в тексте и собирает content (текст + image_url data-URL)."""

    def __init__(self, workdir: Path, guard: PathGuard, config: "Config"):
        self.workdir = Path(workdir)
        self.guard = guard
        self.config = config

    def supports_vision(self) -> bool:
        return model_supports_vision(self.config.model)

    def find_images(self, text: str) -> list[Path]:
        found: list[Path] = []
        seen: set[str] = set()
        for match in _IMAGE_PATH_RE.finditer(text or ""):
            candidate = next((group for group in match.groups() if group), "")
            if not candidate:
                continue
            target = self.guard.resolve(candidate)
            if target is None or not target.exists() or not target.is_file():
                continue
            key = str(target)
            if key in seen:
                continue
            seen.add(key)
            found.append(target)
        return found

    def build_user_content(self, text: str) -> AttachmentResult:
        images = self.find_images(text)
        if not images:
            return AttachmentResult(content=text)

        if not self.supports_vision():
            return AttachmentResult(
                content=text,
                images=[str(path) for path in images],
                warnings=[
                    f"модель {self.config.model} не поддерживает изображения — передаю только текст; "
                    "выбери vision-модель: /model list"
                ],
            )

        parts: list[dict] = [{"type": "text", "text": text}]
        loaded: list[str] = []
        warnings: list[str] = []
        for path in images:
            try:
                size = path.stat().st_size
            except OSError as e:
                warnings.append(f"не удалось прочитать {path.name}: {e}")
                continue
            if size > MAX_IMAGE_BYTES:
                warnings.append(
                    f"изображение {path.name} больше {MAX_IMAGE_BYTES // (1024 * 1024)} МБ — пропущено"
                )
                continue
            try:
                data = path.read_bytes()
            except OSError as e:
                warnings.append(f"не удалось прочитать {path.name}: {e}")
                continue
            mime = mimetypes.guess_type(path.name)[0] or "image/png"
            data_url = f"data:{mime};base64," + base64.b64encode(data).decode("ascii")
            parts.append({"type": "image_url", "image_url": {"url": data_url}})
            loaded.append(str(path))

        if not loaded:
            return AttachmentResult(content=text, warnings=warnings)
        return AttachmentResult(content=parts, images=loaded, warnings=warnings)
