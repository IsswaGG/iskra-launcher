#!/usr/bin/env bash
# Сборка «Искры» под Linux в один каталог (PyInstaller), запуск без Python.
#
# Запускать НА LINUX из корня проекта:
#   bash installer/linux/build-linux.sh
#
# Требуется: python3 (3.10+), python3-tk, pip.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

OUT="$ROOT/dist-linux"
VENV="$ROOT/.venv-linux"

echo "== Искра: сборка для Linux =="
python3 - <<'PY'
import sys
if sys.version_info < (3, 10):
    raise SystemExit("Нужен Python 3.10+")
try:
    import tkinter  # noqa: F401
except Exception:
    raise SystemExit("Нет Tkinter: sudo apt install python3-tk")
PY

if [ ! -d "$VENV" ]; then
    python3 -m venv "$VENV"
fi
# shellcheck disable=SC1091
source "$VENV/bin/activate"
python -m pip install --upgrade pip >/dev/null
python -m pip install pyinstaller >/dev/null

rm -rf "$OUT" build-mac

python -m PyInstaller \
    --noconfirm --clean --windowed --onedir \
    --name Iskra \
    --distpath "$OUT" \
    --workpath "$ROOT/build-linux" \
    --specpath "$ROOT/build-linux" \
    --add-data "assets:assets" \
    Iskra.py

echo
echo "Готово: $OUT/Iskra/Iskra"
echo "Запуск: $OUT/Iskra/Iskra"
echo "Упаковка: tar -czf Iskra-linux.tar.gz -C $OUT Iskra"
