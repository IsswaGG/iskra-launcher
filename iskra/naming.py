"""Короткие названия версий и сборок: ограничение длины, snapshot-версии вида S-8."""

from __future__ import annotations

import re

MAX_NAME = 24          # предел названия сборки
CARD_NAME = 22         # сколько влезает в карточку


def short_version(vid: str) -> str:
    """26.4-snapshot-8 → S-8, 1.21.8 → 1.21.8, 24w14a → 24w14a."""
    text = str(vid or "").strip()
    if not text:
        return "—"
    match = re.match(r"^(\d+\.\d+)-snapshot-(\d+)$", text)
    if match:
        return f"{match.group(1)} snapshot-{match.group(2)}"
    match = re.match(r"^(\d+(?:\.\d+)*)-(pre|rc)(\d+)$", text)
    if match:
        return f"{match.group(1)}-{match.group(2)}{match.group(3)}"
    return text


def short_loader(loader: str) -> str:
    text = str(loader or "").strip().lower()
    if text in ("", "vanilla"):
        return "vanilla"
    return text


def fit(text: str, limit: int = MAX_NAME) -> str:
    """Обрезает длинное имя, чтобы не ломать вёрстку кнопок."""
    value = " ".join(str(text or "").split())
    if len(value) <= limit:
        return value
    return value[: max(1, limit - 1)].rstrip() + "…"


def clean_name(text: str, limit: int = MAX_NAME) -> str:
    """Название сборки: без лишних пробелов, не длиннее предела."""
    value = " ".join(str(text or "").split()) or "Сборка"
    return value[:limit].strip()


LOADER_NAMES = {
    "vanilla": "",
    "fabric": "Fabric",
    "quilt": "Quilt",
    "forge": "Forge",
    "neoforge": "NeoForge",
}


def split_loader(version_id: str) -> tuple[str, str]:
    """fabric-loader-0.20.1-26.4-snapshot-8 → (26.4-snapshot-8, fabric)."""
    text = str(version_id or "").strip()
    for prefix, key in (("fabric-loader-", "fabric"), ("quilt-loader-", "quilt")):
        if text.startswith(prefix):
            rest = text[len(prefix):]
            _head, _, tail = rest.partition("-")
            return (tail or rest), key
    if "-forge-" in text:
        base, _, _loader = text.partition("-forge-")
        return base, "forge"
    if text.startswith("neoforge-"):
        rest = text[len("neoforge-"):]
        _head, _, tail = rest.partition("-")
        return (tail or rest), "neoforge"
    return text, "vanilla"


def version_badge(version_id: str, mc_version: str = "") -> str:
    """26.4-snapshot-8 → «26.4 S-8», 1.21.8 → «1.21.8»."""
    base = str(mc_version or "").strip() or split_loader(version_id)[0]
    match = re.match(r"^(\d+\.\d+)-snapshot-(\d+)$", base)
    if match:
        return f"{match.group(1)} snapshot-{match.group(2)}"
    return short_version(base)


def version_label(version_id: str, mc_version: str = "", loader: str = "") -> str:
    """Полная подпись: версия, snapshot, загрузчик без версии — «26.4 S-8 Fabric»."""
    base, kind = split_loader(version_id)
    kind = (loader or kind or "").lower() or "vanilla"
    parts = [version_badge(mc_version or base, mc_version or base)]
    name = LOADER_NAMES.get(kind, "")
    if name:
        parts.append(name)
    return " ".join(part for part in parts if part)


def plural(count: int, one: str, few: str, many: str) -> str:
    """Склонение: 1 версия / 2 версии / 5 версий."""
    value = abs(int(count))
    if value % 10 == 1 and value % 100 != 11:
        return one
    if 2 <= value % 10 <= 4 and not 12 <= value % 100 <= 14:
        return few
    return many
