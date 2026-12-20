"""Двойной клик по этому файлу запускает лаунчер «Искра» без консольного окна."""

import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from iskra.__main__ import main  # noqa: E402  (путь к пакету добавлен выше)

if __name__ == "__main__":
    raise SystemExit(main())