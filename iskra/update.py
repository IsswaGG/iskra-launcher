"""Автообновление лаунчера: проверка манифеста, скачивание и замена exe."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from . import APP_VERSION


@dataclass
class Release:
    version: str
    url: str
    sha1: str = ""
    size: int = 0
    notes: str = ""


def parse_version(text: str) -> tuple[int, ...]:
    parts: list[int] = []
    for chunk in str(text or "0").replace("-", ".").split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        if digits:
            parts.append(int(digits))
    return tuple(parts or [0])


def is_newer(candidate: str, current: str = APP_VERSION) -> bool:
    return parse_version(candidate) > parse_version(current)


def parse_manifest(data) -> Release | None:
    if not isinstance(data, dict):
        return None
    version = str(data.get("version") or "").strip()
    url = str(data.get("url") or "").strip()
    if not version or not url:
        return None
    try:
        size = int(data.get("size") or 0)
    except (TypeError, ValueError):
        size = 0
    return Release(version=version, url=url, sha1=str(data.get("sha1") or ""),
                   size=size, notes=str(data.get("notes") or ""))


def check(net, manifest_url: str) -> Release | None:
    """Возвращает новую версию, если она свежее текущей."""
    manifest_url = (manifest_url or "").strip()
    if not manifest_url:
        return None
    data = net.get_json(manifest_url, attempts=2)
    release = parse_manifest(data)
    if release is None:
        return None
    return release if is_newer(release.version) else None


def download(net, release: Release, progress=None, token=None) -> Path:
    """Скачивает новый exe во временную папку."""
    target = Path(tempfile.gettempdir()) / f"Iskra-{release.version}.exe"
    if target.is_file():
        try:
            target.unlink()
        except OSError:
            pass
    net.download(release.url, target, sha1=release.sha1 or None,
                 size=release.size or None, on_bytes=progress, token=token)
    return target


def can_apply() -> bool:
    """Замена exe возможна только в установленной (собранной) версии."""
    return bool(getattr(sys, "frozen", False)) and sys.platform.startswith("win")


def apply(new_file: Path, exe_path: Path | None = None) -> bool:
    """Подменяет exe после выхода лаунчера и запускает его заново."""
    if not can_apply():
        return False
    exe_path = Path(exe_path or sys.executable)
    if not exe_path.is_file() or not Path(new_file).is_file():
        return False
    script = Path(tempfile.gettempdir()) / "iskra-update.cmd"
    body = f"""@echo off
chcp 65001 >nul
timeout /t 2 /nobreak >nul
:wait
tasklist /fi "imagename eq {exe_path.name}" 2>nul | find /i "{exe_path.name}" >nul
if not errorlevel 1 (
    timeout /t 1 /nobreak >nul
    goto wait
)
move /y "{exe_path}" "{exe_path}.old" >nul
move /y "{new_file}" "{exe_path}" >nul
start "" "{exe_path}"
timeout /t 3 /nobreak >nul
del "{exe_path}.old" >nul 2>&1
del "%~f0"
"""
    try:
        script.write_text(body, encoding="oem")
    except (OSError, LookupError):
        script.write_text(body, encoding="utf-8")
    creation = 0x08000000 if sys.platform.startswith("win") else 0
    subprocess.Popen(["cmd", "/c", str(script)], creationflags=creation, close_fds=True)
    return True

def install_from_file(source) -> Path:
    """Готовит выбранный вручную exe к замене (копирует во временную папку)."""
    source = Path(source)
    if not source.is_file():
        raise RuntimeError("Файл не найден")
    if source.suffix.lower() not in (".exe",):
        raise RuntimeError("Нужен файл Iskra.exe")
    target = Path(tempfile.gettempdir()) / f"Iskra-manual-{int(time.time())}.exe"
    target.write_bytes(source.read_bytes())
    return target


def cleanup_old(exe_path: Path | None = None) -> bool:
    """Удаляет exe.old после успешного запуска новой версии."""
    target = Path(str(exe_path or sys.executable) + ".old")
    try:
        if target.is_file():
            target.unlink()
            return True
    except OSError:
        pass
    return False
