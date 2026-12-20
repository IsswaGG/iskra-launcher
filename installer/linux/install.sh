#!/usr/bin/env bash
# Установка «Искры» на Linux (в домашнюю папку, без root)
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_SRC="$HERE/app"

DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
APP_DIR="$DATA_HOME/iskra/app"
DATA_DIR="$DATA_HOME/iskra/data"
BIN_DIR="$HOME/.local/bin"
ICON_DIR="$DATA_HOME/icons/hicolor/256x256/apps"
MENU_DIR="$DATA_HOME/applications"

echo "Искра — установка"
echo "  код:    $APP_DIR"
echo "  данные: $DATA_DIR"

if ! command -v python3 >/dev/null 2>&1; then
    echo "Ошибка: нужен python3" >&2
    echo "  Debian/Ubuntu: sudo apt install python3" >&2
    exit 1
fi
if ! python3 -c 'import tkinter' >/dev/null 2>&1; then
    echo "Ошибка: нет Tkinter. Установи пакет:" >&2
    echo "  Debian/Ubuntu: sudo apt install python3-tk" >&2
    echo "  Fedora:        sudo dnf install python3-tkinter" >&2
    echo "  Arch:          sudo pacman -S tk" >&2
    exit 1
fi

# Java нужна для игры; лаунчер умеет качать рантайм, но системная надёжнее
if ! command -v java >/dev/null 2>&1; then
    echo
    echo "Java не найдена. Лаунчер попробует скачать её сам,"
    echo "но можно поставить заранее:"
    echo "  Debian/Ubuntu: sudo apt install openjdk-21-jre-headless"
    echo "  Fedora:        sudo dnf install java-21-openjdk-headless"
    echo "  Arch:          sudo pacman -S jre21-openjdk-headless"
    echo "  Или Adoptium:  https://adoptium.net/temurin/releases/"
    echo
fi

rm -rf "$APP_DIR"
mkdir -p "$APP_DIR" "$BIN_DIR" "$ICON_DIR" "$MENU_DIR"
cp -a "$APP_SRC/." "$APP_DIR/"
mkdir -p "$DATA_DIR"

install -m 644 "$APP_DIR/assets/iskra.png" "$ICON_DIR/iskra.png"

cat > "$BIN_DIR/iskra" <<EOF
#!/usr/bin/env bash
exec python3 "$APP_DIR/Iskra.py" "\$@"
EOF
chmod +x "$BIN_DIR/iskra"

sed -e "s|__APP__|$APP_DIR|g" -e "s|__ICON__|$ICON_DIR/iskra.png|g" \
    "$HERE/iskra.desktop" > "$MENU_DIR/iskra.desktop"
chmod 644 "$MENU_DIR/iskra.desktop"

command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$MENU_DIR" || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q "$DATA_HOME/icons/hicolor" 2>/dev/null || true

echo
echo "Готово."
echo "  Запуск:  iskra   (или из меню приложений)"
echo "  Если 'iskra' не находится — добавь в PATH: export PATH=\"\$HOME/.local/bin:\$PATH\""
