"""Извлечение текста из PDF: pdftotext (poppler) или pypdf/PyPDF2."""
from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Optional

from .utils import which

PDF_ERROR_HINT = (
    "❌ не удалось извлечь текст из PDF: установи pdftotext (poppler) "
    "или выполни `pip install pypdf`."
)


def extract_pdf_text(target: Path, max_chars: int = 20000) -> str:
    """Возвращает текст PDF (до max_chars) или понятное сообщение об ошибке."""
    try:
        if target.stat().st_size == 0:
            return "⚠️ PDF-файл пустой."
    except OSError as e:
        return f"❌ не удалось прочитать PDF: {e}"

    text = _extract_with_pdftotext(target)
    if text is None:
        text = _extract_with_pypdf(target)
    if text is None:
        return PDF_ERROR_HINT

    text = text.strip()
    if not text:
        return "⚠️ PDF не содержит извлекаемого текста (возможно, это скан/изображения)."
    if len(text) > max_chars:
        return text[:max_chars] + "\n…(обрезано)"
    return text


def _extract_with_pdftotext(target: Path) -> Optional[str]:
    exe = which("pdftotext")
    if not exe:
        return None
    try:
        proc = subprocess.run(
            [exe, "-layout", str(target), "-"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        if proc.returncode != 0:
            return None
        return proc.stdout or ""
    except Exception:
        return None


def _extract_with_pypdf(target: Path) -> Optional[str]:
    reader_cls = None
    try:
        from pypdf import PdfReader as reader_cls  # type: ignore
    except ImportError:
        try:
            from PyPDF2 import PdfReader as reader_cls  # type: ignore
        except ImportError:
            reader_cls = None
    if reader_cls is None:
        return None
    try:
        reader = reader_cls(str(target))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(pages)
    except Exception:
        return None
