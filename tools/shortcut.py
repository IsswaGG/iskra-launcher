"""Создаёт ярлык «Искра Minecraft» на рабочем столе.

Иконка копируется в %LOCALAPPDATA%\\Iskra: Windows не подхватывает .ico
из путей с кириллицей, поэтому ярлык оставался с системной картинкой.

Запуск: python tools/shortcut.py
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ICON_SRC = ROOT / "assets" / "iskra.ico"
ENTRY = ROOT / "Iskra.pyw"
NAME = "Искра Minecraft.lnk"


def build_script(icon: Path, pythonw: Path) -> str:
    return (
        "$sh = New-Object -ComObject WScript.Shell; "
        "$d = [Environment]::GetFolderPath('Desktop'); "
        f"$l = Join-Path $d '{NAME}'; "
        "$s = $sh.CreateShortcut($l); "
        f"$s.TargetPath = '{pythonw}'; "
        f"$s.Arguments = '\"{ENTRY}\"'; "
        f"$s.WorkingDirectory = '{ROOT}'; "
        f"$s.IconLocation = '{icon},0'; "
        "$s.Description = '\u0418\u0441\u043a\u0440\u0430 \u2014 \u043b\u0430\u0443\u043d\u0447\u0435\u0440 Minecraft'; "
        "$s.Save(); Write-Output $l"
    )


def main() -> int:
    if not ICON_SRC.is_file():
        print("Нет файла иконки:", ICON_SRC)
        return 1
    if not ENTRY.is_file():
        print("Нет стартового файла:", ENTRY)
        return 1

    local = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    icon_dir = local / "Iskra"
    icon_dir.mkdir(parents=True, exist_ok=True)
    icon = icon_dir / "iskra.ico"
    shutil.copy2(ICON_SRC, icon)

    pythonw = Path(sys.base_prefix) / "pythonw.exe"
    if not pythonw.is_file():
        pythonw = Path(sys.executable).with_name("pythonw.exe")
    if not pythonw.is_file():
        print("Не найден pythonw.exe рядом с Python")
        return 1

    result = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", build_script(icon, pythonw)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if result.returncode != 0:
        print("Не удалось создать ярлык:", (result.stderr or result.stdout).strip())
        return 1

    subprocess.run(["ie4uinit.exe", "-show"], capture_output=True)
    print("Ярлык создан:", result.stdout.strip() or NAME)
    print("Иконка:", icon)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
