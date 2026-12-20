"""Раскладка папок лаунчера."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from .util import ensure_dir, is_ascii_path, translit


def _base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


LAUNCHER_ROOT = _base_dir()


def assets_dir() -> Path:
    if getattr(sys, "frozen", False):
        bundle = getattr(sys, "_MEIPASS", None)
        if bundle:
            bundled = Path(bundle) / "assets"
            if bundled.is_dir():
                return bundled
    return LAUNCHER_ROOT / "assets"


class Paths:
    def __init__(self, data_dir) -> None:
        self.root = Path(data_dir)

    # --- общее -------------------------------------------------------
    @property
    def data(self) -> Path:
        return self.root

    def ensure(self) -> "Paths":
        ensure_dir(self.root)
        return self

    # --- версии игры -------------------------------------------------
    def versions_dir(self) -> Path:
        return self.root / "versions"

    def version_dir(self, vid: str) -> Path:
        return self.versions_dir() / vid

    def version_json(self, vid: str) -> Path:
        return self.version_dir(vid) / f"{vid}.json"

    def client_jar(self, vid: str) -> Path:
        return self.version_dir(vid) / f"{vid}.jar"

    def natives_dir(self, vid: str) -> Path:
        return self.version_dir(vid) / f"{vid}-natives"

    def version_log_config(self, vid: str) -> Path:
        return self.version_dir(vid) / "log4j.xml"

    # --- библиотеки --------------------------------------------------
    def libraries_dir(self) -> Path:
        return self.root / "libraries"

    def library_file(self, rel_path: str) -> Path:
        return self.libraries_dir() / rel_path

    # --- ресурсы -----------------------------------------------------
    def assets_dir(self) -> Path:
        return self.root / "assets"

    def asset_index_file(self, index_id: str) -> Path:
        return self.assets_dir() / "indexes" / f"{index_id}.json"

    def asset_object(self, sha1: str) -> Path:
        return self.assets_dir() / "objects" / sha1[:2] / sha1

    def virtual_assets_dir(self, index_id: str) -> Path:
        return self.assets_dir() / "virtual" / index_id

    def legacy_resources_dir(self, game_dir: Path) -> Path:
        return Path(game_dir) / "resources"

    # --- сборки / инстансы -------------------------------------------
    def instances_dir(self) -> Path:
        return self.root / "instances"

    def instance_dir(self, iid: str) -> Path:
        return self.instances_dir() / iid

    # --- java --------------------------------------------------------
    def runtimes_dir(self) -> Path:
        return self.root / "runtimes"

    def runtime_dir(self, name: str) -> Path:
        return self.runtimes_dir() / name

    # --- прочее ------------------------------------------------------
    def logs_dir(self) -> Path:
        return self.root / "logs"

    def cache_dir(self) -> Path:
        return self.root / "cache"


_SEGMENT = re.compile(r"[^a-z0-9_-]+")
_SPACE_PARENT = re.compile(r"[A-Za-z0-9._\- ]+$")


def safe_segment(text: str) -> str:
    """Имя папки только из латиницы, цифр, дефиса и подчёркивания."""
    value = translit(str(text or ""))
    value = _SEGMENT.sub("-", value).strip("-_")
    return value or "iskra"


def _parents_ok(path: Path) -> bool:
    parts = list(path.parts)
    return all(_SPACE_PARENT.match(part) is not None for part in parts)


def _fallback_dir() -> Path | None:
    candidates = []
    if sys.platform.startswith("win"):
        local = os.environ.get("LOCALAPPDATA")
        if local:
            candidates.append(Path(local) / "Iskra" / "data")
        candidates.append(Path("C:/Games/Iskra/data"))
        candidates.append(Path("C:/Iskra/data"))
        public = os.environ.get("PUBLIC")
        if public:
            candidates.append(Path(public) / "Iskra" / "data")
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
        candidates.append(Path(base) / "iskra" / "data")
        candidates.append(Path("/tmp") / "iskra" / "data")
    for candidate in candidates:
        if is_ascii_path(candidate):
            return candidate
    return None


def _under_user_profile(path: Path) -> bool:
    parts = path.parts
    if len(parts) >= 2 and parts[1].lower() in ("users", "documents and settings"):
        return True
    try:
        home = Path.home().resolve()
    except OSError:
        return False
    try:
        path.relative_to(home)
        return True
    except ValueError:
        return False


def sanitize_data_dir(path) -> tuple[Path, str | None]:
    """Убирает кириллицу из пути данных.

    Профиль пользователя (C:\\Users\\...) не переименовываем — уходим в безопасную папку.
    Остальные пути транслитерируем посегментно: D:\\Игры\\Искра -> D:\\igry\\iskra.
    """
    original = Path(path)
    try:
        original = original.resolve()
    except OSError:
        pass
    if is_ascii_path(original):
        return original, None

    if _under_user_profile(original):
        fallback = _fallback_dir()
        if fallback is None:
            return original, None
        note = ("В пути к профилю есть кириллица, поэтому данные перенесены "
                f"в безопасную папку:\\n{fallback}\\nБыло: {original}")
        return fallback, note

    parts = list(original.parts)
    fixed_parts = [parts[0]]
    for part in parts[1:]:
        fixed_parts.append(part if _SPACE_PARENT.match(part) and part.isascii() else safe_segment(part))
    fixed = Path(*fixed_parts)
    note = (f"Папка данных переименована в латиницу: {fixed}\\nБыло: {original}")
    return fixed, note
