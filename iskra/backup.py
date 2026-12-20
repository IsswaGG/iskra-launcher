"""Резервные копии: полная копия и автобэкап перед обновлением."""

from __future__ import annotations

import json
import os
import shutil
import time
import zipfile
from pathlib import Path

MANIFEST = "iskra-backup.json"

# что не кладём в автобэкап перед обновлением
SKIP_DIRS = {"versions", "libraries", "assets", "runtimes", "logs", "cache", "backups"}
KEEP = 3


def default_name() -> str:
    return f"Iskra-backup-{time.strftime('%Y%m%d-%H%M%S')}.zip"


def _iter_files(root: Path):
    for current, dirs, files in os.walk(root):
        for name in files:
            path = Path(current) / name
            try:
                if path.is_file():
                    yield path
            except OSError:
                continue


def _add_tree(zf, root: Path, prefix: str, skip: set[str], on_progress=None,
              counter: list[int] | None = None) -> None:
    for path in _iter_files(root):
        rel = path.relative_to(root)
        if skip and rel.parts and rel.parts[0] in skip:
            continue
        try:
            zf.write(path, f"{prefix}/{str(rel).replace(os.sep, '/')}")
        except (OSError, zipfile.BadZipFile):
            continue
        if counter is not None:
            counter[0] += 1
            if on_progress is not None:
                on_progress(counter[0], 0, str(path))


def create_backup(service, target, include_program: bool = True,
                  include_versions: bool = True, on_progress=None) -> Path:
    """Полная копия: программа, config.json и вся папка данных."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    data_dir = Path(service.paths.data)
    import sys

    program_dir = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else None

    entries: list[tuple[Path, str]] = []
    config_path = Path(service.settings.file)
    if config_path.is_file():
        entries.append((config_path, "config.json"))

    heavy = {"versions", "libraries", "assets", "runtimes"}
    for path in _iter_files(data_dir):
        rel = path.relative_to(data_dir)
        if not include_versions and rel.parts and rel.parts[0] in heavy:
            continue
        entries.append((path, "data/" + str(rel).replace(os.sep, "/")))

    if include_program and program_dir is not None:
        for path in _iter_files(program_dir):
            if path.resolve() == target.resolve():
                continue
            rel = path.relative_to(program_dir)
            entries.append((path, "program/" + str(rel).replace(os.sep, "/")))

    manifest = {
        "format": 1,
        "kind": "full",
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "install_id": str((service.settings.data.get("consent") or {}).get("install_id") or ""),
        "accounts": len(service.settings.data.get("accounts") or []),
        "instances": len(service.instances.list()),
        "include_program": bool(program_dir) and include_program,
        "files": len(entries),
    }

    total = len(entries)
    done = 0
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=1, allowZip64=True) as zf:
        zf.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2))
        for path, arcname in entries:
            if on_progress is not None:
                on_progress(done, total, str(path))
            try:
                zf.write(path, arcname)
            except (OSError, zipfile.BadZipFile):
                continue
            done += 1
    if on_progress is not None:
        on_progress(total, total, "")
    return target


# --------------------------------------------------------------- автобэкап ---
def auto_dir(service) -> Path:
    return Path(service.paths.data) / "backups" / "auto"


def _prune(folder: Path, keep: int = KEEP) -> None:
    items = sorted(folder.glob("update-*.zip"), key=lambda p: p.stat().st_mtime, reverse=True)
    for old in items[keep:]:
        try:
            old.unlink()
        except OSError:
            pass


def verify(archive) -> bool:
    try:
        with zipfile.ZipFile(archive) as zf:
            return zf.testzip() is None
    except (OSError, zipfile.BadZipFile):
        return False


def create_update_backup(service, full: bool = False, on_progress=None) -> tuple[Path, int]:
    """Бэкап перед обновлением: config.json + instances/, при full — всё.

    Возвращает (путь, размер в байтах). Проверяет архив после создания.
    """
    folder = auto_dir(service)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"update-{time.strftime('%Y%m%d-%H%M%S')}.zip"
    data_dir = Path(service.paths.data)
    config_path = Path(service.settings.file)

    skip = set() if full else set(SKIP_DIRS)
    counter = [0]
    total = 0
    for path in _iter_files(data_dir):
        rel = path.relative_to(data_dir)
        if skip and rel.parts and rel.parts[0] in skip:
            continue
        total += 1
    total += 1 if config_path.is_file() else 0

    manifest = {
        "format": 1,
        "kind": "update",
        "full": bool(full),
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "accounts": len(service.settings.data.get("accounts") or []),
        "instances": len(service.instances.list()),
    }

    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=1, allowZip64=True) as zf:
        zf.writestr(MANIFEST, json.dumps(manifest, ensure_ascii=False, indent=2))
        if config_path.is_file():
            zf.write(config_path, "config.json")
            counter[0] += 1
            if on_progress is not None:
                on_progress(counter[0], total, "config.json")
        _add_tree(zf, data_dir, "data", skip, on_progress, counter)

    if not verify(target):
        raise RuntimeError("Архив создан, но проверка не прошла")

    _prune(folder)
    size = target.stat().st_size if target.exists() else 0
    if on_progress is not None:
        on_progress(total, total, str(target))
    return target, size


def read_manifest(archive) -> dict:
    try:
        with zipfile.ZipFile(archive) as zf:
            if MANIFEST in zf.namelist():
                return json.loads(zf.read(MANIFEST).decode("utf-8", "ignore")) or {}
    except (OSError, zipfile.BadZipFile):
        pass
    return {}


def human_manifest(archive) -> str:
    info = read_manifest(archive)
    if not info:
        return ""
    parts = [f"создана {info.get('created', '?')}"]
    if info.get("accounts"):
        parts.append(f"аккаунтов: {info['accounts']}")
    if info.get("instances"):
        parts.append(f"сборок: {info['instances']}")
    return ", ".join(parts)
