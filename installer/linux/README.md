# «Искра» для Linux

Лаунчер написан на Python + Tkinter, поэтому на Linux он запускается из исходников —
без сборки и без сторонних библиотек.

## Что нужно

- `python3` (3.10+)
- Tkinter — обычно отдельный пакет:

| Дистрибутив | Пакет |
|---|---|
| Debian / Ubuntu / Mint | `sudo apt install python3-tk` |
| Fedora | `sudo dnf install python3-tkinter` |
| Arch / Manjaro | `sudo pacman -S tk` |
| openSUSE | `sudo zypper install python3-tk` |

Java Minecraft лаунчер скачает сам (как и на Windows).

## Установка

```bash
tar -xzf Iskra-linux.tar.gz
cd iskra-linux
./install.sh
```

Скрипт кладёт программу в `~/.local/share/iskra/app`, создаёт команду `iskra`
и ярлык в меню приложений. Права root не нужны.

Запуск:

```bash
iskra
```

Если команда не находится — добавь `~/.local/bin` в PATH:

```bash
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.bashrc
```

Данные (аккаунты, сборки, миры) лежат отдельно: `~/.local/share/iskra/data`.

## Удаление

```bash
./uninstall.sh
```

Удаляет программу и ярлык; папку с аккаунтами и сборками не трогает —
её можно стереть вручную (`rm -rf ~/.local/share/iskra/data`).

## Запуск без установки

```bash
cd app
python3 Iskra.py
```

## Отличия от Windows-версии

- нет Rich Presence (используется локальный канал Discord под Windows);
- подпись окна Minecraft ником (`Minecraft 1.12.2 — ник`) работает только на Windows;
- конвертация фона картинкой — только Windows (PowerShell);
- всё остальное — версии, загрузчики, моды, сборки, темы, несколько клиентов — работает так же.

## Ограничения

Проверено на Windows. Linux-часть написана с расчётом на стандартные Tk/XDG-пути,
но вживую здесь не запускалась: если что-то не стартует — пришли вывод
`python3 Iskra.py` из терминала, поправлю.
