"""Общие утилиты: файлы, хеши, maven-координаты, прогресс, offline-UUID."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import re
import shutil
import tempfile
import threading
import time
import uuid as _uuid
from pathlib import Path

def _detect_platform() -> tuple[str, str]:
    """Имя ОС и архитектура в терминах манифеста Minecraft."""
    import platform as _platform

    machine = (_platform.machine() or "").lower()
    if sys.platform.startswith("win"):
        return "windows", "x86_64" if machine in ("amd64", "x86_64") else "x86"
    if sys.platform == "darwin":
        return "osx", "arm64" if machine in ("arm64", "aarch64") else "x86_64"
    if machine in ("x86_64", "amd64"):
        return "linux", "x86_64"
    if machine in ("i386", "i686", "x86"):
        return "linux", "x86"
    return "linux", machine or "x86_64"


OS_NAME, ARCH = _detect_platform()


class Cancelled(Exception):
    """Операция отменена пользователем."""


class CancelToken:
    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    def reset(self) -> None:
        self._event.clear()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def raise_if_cancelled(self) -> None:
        if self._event.is_set():
            raise Cancelled()


class Progress:
    """Потокобезопасный аккумулятор прогресса загрузки."""

    def __init__(self, callback=None) -> None:
        self._cb = callback
        self._lock = threading.Lock()
        self.stage = ""
        self.detail = ""
        self.done = 0
        self.total = 0
        self.t0 = time.time()
        self._last = 0.0

    def set_stage(self, stage: str, detail: str = "") -> None:
        with self._lock:
            self.stage = stage
            self.detail = detail
        self.emit(force=True)

    def add_total(self, n: int) -> None:
        with self._lock:
            self.total += int(n)

    def add_done(self, n: int) -> None:
        with self._lock:
            self.done += int(n)
        self.emit()

    def reset_counters(self) -> None:
        with self._lock:
            self.done = 0
            self.total = 0
            self.t0 = time.time()

    def snapshot(self):
        with self._lock:
            return self.stage, self.detail, self.done, self.total, max(time.time() - self.t0, 0.001)

    def emit(self, force: bool = False) -> None:
        if self._cb is None:
            return
        now = time.time()
        if not force and now - self._last < 0.1:
            return
        self._last = now
        try:
            self._cb(*self.snapshot())
        except Exception:  # noqa: BLE001 - колбэк UI не должен ломать загрузку
            pass


def ensure_dir(path) -> Path:
    p = Path(path)
    p.mkdir(parents=True, exist_ok=True)
    return p


def sha1_file(path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(chunk)
            if not block:
                break
            h.update(block)
    return h.hexdigest()


def file_matches(path, sha1: str | None = None, size: int | None = None) -> bool:
    p = Path(path)
    try:
        st = os.stat(p)
    except OSError:
        return False
    if size is not None and st.st_size != size:
        return False
    if sha1:
        return sha1_file(p) == sha1.lower()
    return True


def human_size(n) -> str:
    value = float(n or 0)
    if value < 1024:
        return f"{value:.0f} Б"
    for unit in ("КБ", "МБ", "ГБ"):
        value /= 1024.0
        if value < 1024 or unit == "ГБ":
            return f"{value:.1f} {unit}"
    return f"{value:.1f} ГБ"


def human_speed(bps) -> str:
    return human_size(bps) + "/с" if bps else ""


def format_duration(seconds: float) -> str:
    seconds = int(max(seconds, 0))
    if seconds < 60:
        return f"{seconds} с"
    if seconds < 3600:
        return f"{seconds // 60} мин {seconds % 60:02d} с"
    return f"{seconds // 3600} ч {(seconds % 3600) // 60:02d} мин"


def offline_uuid(name: str) -> str:
    """UUID как у серверов offline-mode: MD5("OfflinePlayer:<ник>"), версия 3."""
    digest = bytearray(hashlib.md5(f"OfflinePlayer:{name}".encode("utf-8")).digest())
    digest[6] = (digest[6] & 0x0F) | 0x30
    digest[8] = (digest[8] & 0x3F) | 0x80
    return str(_uuid.UUID(bytes=bytes(digest)))


def maven_parts(name: str) -> dict:
    """Разбор координат group:artifact:version[:classifier][@ext]."""
    base, _, ext = name.partition("@")
    ext = ext or "jar"
    parts = base.split(":")
    group = parts[0]
    artifact = parts[1] if len(parts) > 1 else ""
    version = parts[2] if len(parts) > 2 else ""
    classifier = parts[3] if len(parts) > 3 else ""
    return {"group": group, "artifact": artifact, "version": version, "classifier": classifier, "ext": ext}


def maven_path(name: str) -> str:
    p = maven_parts(name)
    filename = f"{p['artifact']}-{p['version']}"
    if p["classifier"]:
        filename += f"-{p['classifier']}"
    filename += f".{p['ext']}"
    return f"{p['group'].replace('.', '/')}/{p['artifact']}/{p['version']}/{filename}"


def safe_name(name: str, fallback: str = "instance") -> str:
    cleaned = re.sub(r"[^A-Za-zА-Яа-я0-9 _.\-]+", "_", name).strip(" .")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned[:64] or fallback


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def write_json(path, data) -> None:
    path = Path(path)
    ensure_dir(path.parent)
    fd, tmp = tempfile.mkstemp(prefix=".tmp-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def open_in_explorer(path) -> None:
    p = Path(path)
    ensure_dir(p)
    if sys.platform.startswith("win"):
        os.startfile(str(p))  # noqa: S606 - Windows shell
        return
    import subprocess

    opener = "open" if sys.platform == "darwin" else "xdg-open"
    try:
        subprocess.Popen([opener, str(p)], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    except OSError:
        pass


def dir_size(path) -> int:
    total = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(root, name))
            except OSError:
                pass
    return total


def remove_tree(path) -> None:
    shutil.rmtree(path, ignore_errors=True)


def is_ascii_path(path) -> bool:
    """True, если в пути только ASCII — требование Fabric/Quilt к папке игры."""
    try:
        str(path).encode("ascii")
        return True
    except UnicodeEncodeError:
        return False


def is_ascii(text: str) -> bool:
    try:
        text.encode("ascii")
        return True
    except UnicodeEncodeError:
        return False

_TRANSLIT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "kh", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu",
    "я": "ya", "і": "i", "ї": "i", "є": "e", "ґ": "g", "ў": "u",
}


def translit(text: str) -> str:
    """Латиница для имён папок: Fabric не умеет кириллицу в путях."""
    lowered = str(text or "").lower()
    return "".join(_TRANSLIT.get(ch, ch) for ch in lowered)
