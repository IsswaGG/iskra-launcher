"""Сезонные иконки лаунчера для рабочего стола и окна."""

from __future__ import annotations

import base64
import subprocess
import sys
import time
from pathlib import Path

from .paths import assets_dir

SEASONS = ("spring", "summer", "autumn", "winter")
TITLES = {"standard": "Стандартная", "spring": "Весна", "summer": "Лето",
          "autumn": "Осень", "winter": "Зима"}
CREATE_NO_WINDOW = 0x08000000


def current_season(now: time.struct_time | None = None) -> str:
    month = (now or time.localtime()).tm_mon
    if month in (3, 4, 5):
        return "spring"
    if month in (6, 7, 8):
        return "summer"
    if month in (9, 10, 11):
        return "autumn"
    return "winter"


def resolve(settings) -> str:
    """Выбранная иконка: auto → по сезону, иначе конкретная."""
    choice = ""
    try:
        choice = str(((settings.data or {}).get("ui") or {}).get("icon_season") or "auto")
    except AttributeError:
        choice = "auto"
    if choice in TITLES:
        return choice
    return current_season()


def all_titles() -> list[tuple[str, str]]:
    return [("standard", TITLES["standard"])] + [(code, TITLES[code]) for code in SEASONS]


def folder() -> Path:
    return assets_dir() / "seasons"


def png_path(season: str) -> Path:
    if season == "standard":
        return assets_dir() / "iskra.png"
    return folder() / f"{season}-v6.png"


def ico_path(season: str) -> Path:
    if season == "standard":
        return assets_dir() / "iskra.ico"
    return folder() / f"{season}-v6.ico"


def _shortcut_paths() -> list[str]:
    import os

    candidates: list[Path] = []
    try:
        import ctypes

        buffer = ctypes.create_unicode_buffer(260)
        for folder in (0, 0x10):  # рабочий стол, «Автоматически размещённые рабочие столы»
            if ctypes.windll.shell32.SHGetFolderPathW(None, folder, None, 0, buffer) == 0:
                if buffer.value:
                    candidates.append(Path(buffer.value) / "Искра.lnk")
    except Exception:  # noqa: BLE001
        pass
    profile = Path(os.environ.get("USERPROFILE") or Path.home())
    candidates.append(profile / "Desktop" / "Искра.lnk")
    for env in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        base = os.environ.get(env)
        if base:
            candidates.append(Path(base) / "Desktop" / "Искра.lnk")
    appdata = Path(os.environ.get("APPDATA") or "")
    candidates.append(appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs"
                      / "Искра" / "Искра.lnk")
    candidates.append(appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs"
                      / "Games" / "Искра.lnk")
    seen = set()
    paths = []
    for path in candidates:
        key = str(path).lower()
        if key in seen:
            continue
        seen.add(key)
        if path.is_file():
            paths.append(str(path))
    return paths


def apply_shortcut_icon(season: str) -> bool:
    """Меняет иконку ярлыков на рабочем столе и в «Пуске»."""
    if not sys.platform.startswith("win"):
        return False
    ico = ico_path(season)
    if not ico.is_file():
        return False
    links = _shortcut_paths()
    if not links:
        return False
    body = ["$w = New-Object -ComObject WScript.Shell"]
    for link in links:
        safe = link.replace("'", "''")
        icon = str(ico).replace("'", "''")
        body.append(f"$s = $w.CreateShortcut('{safe}'); $s.IconLocation = '{icon},0'; $s.Save()")
    script = "\n".join(body)
    encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    try:
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy",
                        "Bypass", "-EncodedCommand", encoded],
                       capture_output=True, creationflags=CREATE_NO_WINDOW, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False
    return True


def sync_shortcuts(settings) -> bool:
    """При старте лаунчера обновляет иконку ярлыков под выбранный сезон."""
    if not sys.platform.startswith("win"):
        return False
    season = resolve(settings)
    ico = ico_path(season)
    if not ico.is_file():
        return False
    import os

    marker = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "Iskra" / "icon_season.txt"
    key = f"{season}|{ico}"
    try:
        if marker.is_file() and marker.read_text(encoding="utf-8").strip() == key:
            return False
    except OSError:
        pass
    if not apply_shortcut_icon(season):
        return False
    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(key, encoding="utf-8")
    except OSError:
        pass
    return True
