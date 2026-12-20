"""Настройки лаунчера (config.json) и выбор папки данных."""

from __future__ import annotations

import copy
import sys
from pathlib import Path

import os
import shutil

from .paths import LAUNCHER_ROOT, Paths
from .util import is_ascii_path, read_json, write_json

DEFAULTS = {
    "version": 1,
    "data_dir": "",
    "blocked": {"enabled": False, "contact": "@lovemax", "note": ""},
    "consent": {"accepted": False, "install_id": "", "pending": False,
                "accepted_at": ""},
    "accounts": [],
    "current_account": "",
    "java": {
        "path": "",
        "auto": True,
    },
    "launch": {
        "ram_min_mb": 1024,
        "ram_max_mb": 4096,
        "width": 1280,
        "height": 720,
        "custom_resolution": False,
        "fullscreen": True,
        "jvm_args": "",
        "game_args": "",
    },
    "appearance": {
        "scheme": "dark",
        "accent": "spark",
        "accent_custom": "#ff7a45",
        "text": "auto",
        "text_custom": "#e8ebf5",
        "background": {"mode": "solid", "image": "", "opacity": 85},
    },
    "ui": {"show_journal": True, "show_copy": True, "crash_dialog": True,
           "tray": False},
    "integrations": {"discord": True, "discord_client_id": ""},
    "updates": {"auto": True, "url": ""},
        "last_instance": "",
    "first_run": True,
    "window": {"w": 1180, "h": 740},
}

def _config_path() -> Path:
    """Настройки не должны теряться при обновлении лаунчера.

    Портативный config.json рядом с exe имеет приоритет (если уже есть),
    иначе в собранной версии берём постоянный путь в профиле.
    """
    portable = LAUNCHER_ROOT / "config.json"
    if not getattr(sys, "frozen", False):
        return portable

    base = os.environ.get("LOCALAPPDATA") or str(Path.home())
    profile = Path(base) / "Iskra" / "config.json"
    if profile.is_file():
        return profile
    if portable.is_file():
        # переносим настройки из папки лаунчера в профиль (установщик их не трогает)
        try:
            profile.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(portable, profile)
        except OSError:
            pass
        return profile
    return profile


CONFIG_FILE = _config_path()


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


class Settings:
    def __init__(self, config_file: Path | None = None) -> None:
        self.file = Path(config_file or CONFIG_FILE)
        self.data = copy.deepcopy(DEFAULTS)
        self._paths: Paths | None = None

    # --- загрузка / сохранение ---------------------------------------
    def load(self) -> "Settings":
        raw = read_json(self.file, None)
        if isinstance(raw, dict):
            self.data = _merge(DEFAULTS, raw)
        elif self.file.is_file():
            # файл есть, но не читается — не затираем его при сохранении
            self._load_failed = True
            try:
                backup = self.file.with_name(self.file.name + ".broken")
                shutil.copy2(self.file, backup)
            except OSError:
                pass
        return self

    def save(self) -> None:
        if getattr(self, "_load_failed", False):
            # не перезаписываем непрочитанный конфиг: сначала страховка
            try:
                backup = self.file.with_name(self.file.name + ".broken")
                if self.file.is_file() and not backup.is_file():
                    shutil.copy2(self.file, backup)
            except OSError:
                pass
        try:
            write_json(self.file, self.data)
        except OSError:
            # папка лаунчера может быть доступна только на чтение — не падаем
            pass

    def get(self, dotted: str, default=None):
        node = self.data
        for part in dotted.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, dotted: str, value) -> None:
        node = self.data
        parts = dotted.split(".")
        for part in parts[:-1]:
            if not isinstance(node.get(part), dict):
                node[part] = {}
            node = node[part]
        node[parts[-1]] = value

    # --- пути ---------------------------------------------------------
    @property
    def paths(self) -> Paths:
        if self._paths is None:
            self._paths = Paths(self.resolve_data_dir())
        return self._paths

    def resolve_data_dir(self) -> Path:
        path = self._resolve_data_dir_raw()
        from .paths import sanitize_data_dir

        safe, note = sanitize_data_dir(path)
        if note:
            self.data_dir_note = note
            if safe != Path(path):
                self.data["data_dir"] = str(safe)
        return safe

    def _resolve_data_dir_raw(self) -> Path:
        configured = str(self.data.get("data_dir") or "").strip()
        if configured:
            return Path(configured).expanduser()
        if not sys.platform.startswith("win"):
            base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
            return Path(base) / "iskra" / "data"
        if getattr(sys, "frozen", False):
            # установленная версия держит данные в профиле, как и раньше
            base = os.environ.get("LOCALAPPDATA") or str(Path.home())
            return Path(base) / "Iskra" / "data"
        portable = LAUNCHER_ROOT / "data"
        if is_ascii_path(portable):
            return portable
        # Fabric/Quilt не работают, если в пути к папке игры есть кириллица —
        # уводим данные в ASCII-папку профиля.
        base = os.environ.get("LOCALAPPDATA") or str(Path.home())
        return Path(base) / "Iskra" / "data"

    def migrate_data_dir(self) -> str | None:
        """Переносит старую portable-папку data в ASCII-расположение."""
        if str(self.data.get("data_dir") or "").strip():
            return None
        portable = LAUNCHER_ROOT / "data"
        target = self.resolve_data_dir()
        if portable == target or not portable.is_dir() or target.exists():
            return None
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            try:
                portable.rename(target)
            except OSError:
                shutil.move(str(portable), str(target))
        except OSError:
            return None
        return str(target)

    def set_data_dir(self, path) -> None:
        self.data["data_dir"] = str(Path(path))
        self._paths = None
        self.data_dir_note: str | None = None

    # --- удобные геттеры ---------------------------------------------
    @property
    def launch(self) -> dict:
        return self.data.setdefault("launch", {})

    @property
    def java(self) -> dict:
        return self.data.setdefault("java", {})

    def ram(self) -> tuple[int, int]:
        lo = int(self.launch.get("ram_min_mb", 1024))
        hi = int(self.launch.get("ram_max_mb", 4096))
        if hi < lo:
            hi = lo
        return lo, hi
