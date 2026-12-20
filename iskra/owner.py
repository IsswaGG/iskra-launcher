"""Код владельца: только он может включить «требуется обновление»."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

DEFAULT_CODE = "iskra-owner"     # сменить: Iskra.exe --owner-code НОВЫЙКОД
DEFAULT_HASH = hashlib.sha256(DEFAULT_CODE.encode("utf-8")).hexdigest()


def hash_code(code: str) -> str:
    return hashlib.sha256(str(code or "").strip().encode("utf-8")).hexdigest()


def is_owner(settings, code: str) -> bool:
    stored = str((settings.data.get("owner_code_hash") or "")).strip()
    expected = stored or DEFAULT_HASH
    return bool(code) and hash_code(code) == expected


def set_code(settings, code: str) -> None:
    settings.data["owner_code_hash"] = hash_code(code)
    settings.save()


def block_enabled(settings) -> bool:
    return bool((settings.data.get("blocked") or {}).get("enabled"))


def set_block(settings, enabled: bool) -> None:
    blocked = settings.data.setdefault("blocked", {})
    blocked["enabled"] = bool(enabled)
    blocked.setdefault("contact", "@lovemax")
    blocked.setdefault("note", "")
    settings.save()


def owner_flag_path() -> Path:
    """Личная метка владельца — лежит только на его ПК, в пакеты не попадает."""
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    return base / "Iskra" / "owner.flag"


def is_owner_mode(settings) -> bool:
    if settings is not None and (settings.data or {}).get("owner_mode"):
        return True
    try:
        return owner_flag_path().is_file()
    except OSError:
        return False
