"""Создаёт резервные копии: проект и миры сборок.

Запуск: python tools/backup.py
"""

from __future__ import annotations

import sys
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKUP_DIR = ROOT / "backup"
SKIP_DIRS = {"data", "backup", "__pycache__", ".git", "_shots", "docs"}
WORLD_PARTS = ("saves", "mods", "config", "options.txt", "servers.dat",
               "resourcepacks", "shaderpacks", "instance.json", "usercache.json")


def backup_project(stamp: str) -> Path:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    target = BACKUP_DIR / f"iskra-launcher-{stamp}.zip"
    count = 0
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(ROOT.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(ROOT)
            if any(part in SKIP_DIRS for part in rel.parts):
                continue
            if path.suffix in (".pyc", ".log"):
                continue
            zf.write(path, rel.as_posix())
            count += 1
    print(f"проект: {target.name} — {count} файлов, {target.stat().st_size / 1024:.0f} КБ")
    return target


def backup_instances(stamp: str) -> None:
    sys.path.insert(0, str(ROOT))
    try:
        from iskra.service import LauncherService
    except Exception as exc:  # noqa: BLE001
        print("не удалось загрузить лаунчер:", exc)
        return
    service = LauncherService()
    out_dir = service.paths.data / "backups"
    out_dir.mkdir(parents=True, exist_ok=True)
    for instance in service.instances.list():
        target = out_dir / f"{instance.id}-{stamp}.zip"
        count = 0
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
            for part in WORLD_PARTS:
                path = instance.root / part
                if path.is_file():
                    zf.write(path, part)
                    count += 1
                elif path.is_dir():
                    for item in path.rglob("*"):
                        if item.is_file():
                            zf.write(item, item.relative_to(instance.root).as_posix())
                            count += 1
        print(f"сборка «{instance.name}»: {target.name} — {count} файлов, "
              f"{target.stat().st_size / 1024:.0f} КБ")


def main() -> int:
    stamp = time.strftime("%Y%m%d-%H%M")
    backup_project(stamp)
    backup_instances(stamp)
    print("готово")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
