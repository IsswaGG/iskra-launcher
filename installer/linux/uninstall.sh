#!/usr/bin/env bash
# Удаление «Искры» на Linux
set -euo pipefail

DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
APP_DIR="$DATA_HOME/iskra/app"
BIN="$HOME/.local/bin/iskra"
ICON="$DATA_HOME/icons/hicolor/256x256/apps/iskra.png"
MENU="$DATA_HOME/applications/iskra.desktop"

echo "Искра — удаление"

rm -rf "$APP_DIR"
rm -f "$BIN" "$ICON" "$MENU"

command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$DATA_HOME/applications" || true

echo
echo "Программа удалена."
echo "Аккаунты, сборки и миры остались здесь: $DATA_HOME/iskra/data"
echo "Если они не нужны: rm -rf \"$DATA_HOME/iskra/data\""
