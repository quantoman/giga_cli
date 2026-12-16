#!/usr/bin/env python3
# -*- coding: utf-8 -*-
r"""
Giga CLI — тонкая точка запуска для совместимости (`python giga.py`).
Основной код пакета — в каталоге giga_cli/.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from giga_cli.cli import main  # noqa: E402

if __name__ == "__main__":
    main()
