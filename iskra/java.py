"""Поиск, проверка и автоматическая загрузка Java (Windows и Linux)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
import sys
import tarfile
import time
import zipfile
from pathlib import Path

from .net import NetworkError
from .util import Cancelled, CancelToken, ensure_dir, human_size, read_json, write_json

IS_WINDOWS = sys.platform.startswith("win")
IS_MAC = sys.platform == "darwin"
JAVA_BIN = "java.exe" if IS_WINDOWS else "java"
LAUNCH_BIN = "javaw.exe" if IS_WINDOWS else "java"

RUNTIME_MANIFEST = ("https://piston-meta.mojang.com/v1/products/java-runtime/"
                    "2ec0cc96c44e5a76b9c8b7c39df7210883d12871/all.json")
ADOPTIUM_URL = ("https://api.adoptium.net/v3/binary/latest/{major}/ga/{os}/{arch}/{image}"
                "/hotspot/normal/eclipse")
CREATE_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0
VERSION_RE = re.compile(r'version "([^"]+)"')

PLATFORM_KEY = "windows-x64" if IS_WINDOWS else ("mac-os" if IS_MAC else "linux")
ADOPTIUM_OS = "windows" if IS_WINDOWS else ("mac" if IS_MAC else "linux")

COMMON_DIRS = [
    r"C:\Program Files\Java",
    r"C:\Program Files (x86)\Java",
    r"C:\Program Files\Eclipse Adoptium",
    r"C:\Program Files\Microsoft",
    r"C:\Program Files\Zulu",
    r"C:\Program Files\Amazon Corretto",
    r"C:\Program Files\BellSoft",
    r"C:\Program Files\Semeru",
    r"C:\Program Files\JetBrains",
    r"C:\Program Files\Temurin",
]

LINUX_JVM_DIRS = [
    "/usr/lib/jvm",
    "/usr/java",
    "/opt/java",
    "/opt/jdk",
    "/opt/openjdk",
    "/usr/local/java",
    "/snap/jdk/current",
]


def parse_version_text(text: str) -> tuple[int, str] | None:
    match = VERSION_RE.search(text or "")
    if not match:
        return None
    full = match.group(1)
    parts = full.split(".")
    try:
        major = int(parts[0])
        if major == 1 and len(parts) > 1:
            major = int(parts[1])
    except (ValueError, IndexError):
        return None
    return major, full


def probe_exe(exe) -> dict | None:
    exe = Path(exe)
    if not exe.is_file():
        return None
    kwargs = {}
    if IS_WINDOWS:
        kwargs["creationflags"] = CREATE_NO_WINDOW
    try:
        proc = subprocess.run(
            [str(exe), "-version"],
            capture_output=True, text=True, timeout=25,
            encoding="utf-8", errors="replace", **kwargs,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    parsed = parse_version_text((proc.stdout or "") + (proc.stderr or ""))
    if not parsed:
        return None
    major, full = parsed
    launch = exe
    if IS_WINDOWS:
        javaw = exe.with_name("javaw.exe")
        if javaw.is_file():
            launch = javaw
    return {
        "path": str(exe),
        "launch": str(launch),
        "major": major,
        "version": full,
    }


def _registry_homes() -> list[str]:
    homes: list[str] = []
    try:
        import winreg
    except ImportError:
        return homes
    keys = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\JavaSoft\JDK"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\JavaSoft\Java Development Kit"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\JavaSoft\Java Runtime Environment"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\JavaSoft\JRE"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Eclipse Adoptium\JDK"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\JavaSoft\JDK"),
    ]
    for root, path in keys:
        try:
            with winreg.OpenKey(root, path) as key:
                index = 0
                while True:
                    try:
                        sub = winreg.EnumKey(key, index)
                    except OSError:
                        break
                    index += 1
                    try:
                        with winreg.OpenKey(key, sub) as subkey:
                            home, _ = winreg.QueryValueEx(subkey, "JavaHome")
                            homes.append(home)
                    except OSError:
                        continue
        except OSError:
            continue
    return homes


class JavaManager:
    def __init__(self, net, paths, settings=None) -> None:
        self.net = net
        self._detect_lock = threading.Lock()
        self.paths = paths
        self.settings = settings
        self._detected: list[dict] | None = None
        self._manifest: dict | None = None

    # --- обнаружение ---------------------------------------------------
    def candidates(self) -> list[Path]:
        found: list[Path] = []
        seen: set[str] = set()

        def add(path) -> None:
            if not path:
                return
            try:
                p = Path(path)
            except (ValueError, OSError):
                return
            if p.is_file() and (not IS_WINDOWS or p.suffix.lower() == ".exe"):
                if not os.access(p, os.X_OK) and not IS_WINDOWS:
                    return
                key = str(p).lower()
                if key not in seen:
                    seen.add(key)
                    found.append(p)

        # 1. PATH
        for name in ({JAVA_BIN, LAUNCH_BIN} if IS_WINDOWS else {JAVA_BIN}):
            which = shutil.which(name)
            if which:
                add(which)
        # 2. переменные окружения
        for var in ("JAVA_HOME", "JDK_HOME", "JRE_HOME"):
            home = os.environ.get(var)
            if home:
                add(Path(home) / "bin" / JAVA_BIN)
        if IS_WINDOWS:
            # 3. реестр и стандартные папки
            for home in _registry_homes():
                add(Path(home) / "bin" / "java.exe")
            for base in COMMON_DIRS:
                base_path = Path(base)
                if not base_path.is_dir():
                    continue
                for child in base_path.iterdir():
                    add(child / "bin" / "java.exe")
                    add(child / "jbr" / "bin" / "java.exe")
            local = os.environ.get("LOCALAPPDATA")
            if local:
                for sub in ("Programs\\Eclipse Adoptium", "Programs\\Temurin", "Programs\\Microsoft"):
                    base_path = Path(local) / sub
                    if base_path.is_dir():
                        for child in base_path.iterdir():
                            add(child / "bin" / "java.exe")
        else:
            # 3. стандартные каталоги JVM в Linux/macOS
            for base in LINUX_JVM_DIRS:
                base_path = Path(base)
                if not base_path.is_dir():
                    continue
                for child in base_path.iterdir():
                    add(child / "bin" / "java")
                    add(child / "Contents" / "Home" / "bin" / "java")
            for pattern in ("/usr/lib/jvm/*/bin/java", "/opt/*/bin/java",
                            "/usr/local/*/bin/java"):
                for match in Path("/").glob(pattern.lstrip("/")):
                    add(match)
        # 4. рантаймы, скачанные лаунчером
        runtimes = self.paths.runtimes_dir()
        if runtimes.is_dir():
            for child in runtimes.iterdir():
                add(child / "bin" / JAVA_BIN)
                for inner in child.glob(f"*/bin/{JAVA_BIN}"):
                    add(inner)
        return found

    def detect(self, force: bool = False) -> list[dict]:
        with self._detect_lock:
            if self._detected is not None and not force:
                return self._detected
            result: list[dict] = []
            seen: set[str] = set()
            configured = str((self.settings.java.get("path") if self.settings else "") or "").strip()
            if configured:
                candidate = Path(configured)
                if candidate.is_dir():
                    candidate = candidate / "bin" / JAVA_BIN
                info = probe_exe(candidate)
                if info:
                    info["source"] = "указан вручную"
                    result.append(info)
                    seen.add(info["path"].lower())
            candidates = [exe for exe in self.candidates()
                          if str(exe).lower() not in seen]
            if candidates:
                workers = min(6, len(candidates))
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    infos = list(pool.map(probe_exe, candidates))
            else:
                infos = []
            for info in infos:
                if not info:
                    continue
                key = info["path"].lower()
                if key in seen:
                    continue
                seen.add(key)
                if "runtimes" in info["path"].lower():
                    info["source"] = "загружено лаунчером"
                else:
                    info["source"] = "система"
                result.append(info)
            result.sort(key=lambda item: item["major"], reverse=True)
            self._detected = result
            return result

    def best(self, major: int) -> dict | None:
        items = self.detect()
        exact = [item for item in items if item["major"] == major]
        if exact:
            return exact[0]
        newer = sorted([item for item in items if item["major"] > major], key=lambda i: i["major"])
        if newer:
            return newer[0]
        return items[0] if items else None

    # --- загрузка рантайма ---------------------------------------------
    def runtime_manifest(self, force: bool = False) -> dict:
        if self._manifest is not None and not force:
            return self._manifest
        cache = self.paths.cache_dir() / "java_runtimes.json"
        cached = read_json(cache, None)
        if isinstance(cached, dict) and (time.time() - float(cached.get("fetched") or 0)) < 6 * 3600:
            self._manifest = cached.get("data") or {}
            return self._manifest
        data = self.net.get_json(RUNTIME_MANIFEST)
        self._manifest = data
        write_json(cache, {"fetched": time.time(), "data": data})
        return data

    def ensure(self, component: str, major: int, progress=None, token: CancelToken | None = None) -> dict:
        """Гарантирует наличие подходящей Java. Возвращает описание java."""
        existing = self.best(major)
        if existing and existing["major"] == major:
            return existing
        target = self.paths.runtime_dir(component or f"java{major}")
        exe = target / "bin" / JAVA_BIN
        if exe.is_file():
            info = probe_exe(exe)
            if info and info["major"] >= major:
                info["source"] = "загружено лаунчером"
                return info
        try:
            path = self._download_mojang_runtime(component, target, progress, token)
        except (NetworkError, ValueError, KeyError) as exc:
            if progress is not None:
                progress.set_stage("Java: переключаюсь на Adoptium", str(exc))
            path = self._download_adoptium(major, progress, token)
        info = probe_exe(path)
        if not info:
            raise NetworkError("Не удалось подготовить Java")
        info["source"] = "загружено лаунчером"
        self._detected = None
        return info

    def _download_mojang_runtime(self, component: str, target: Path, progress, token) -> Path:
        data = self.runtime_manifest()
        entries = (data.get(PLATFORM_KEY) or {}).get(component) or []
        if not entries:
            raise ValueError(f"Нет рантайма {component} для {PLATFORM_KEY}")
        entry = entries[0]
        manifest_info = entry.get("manifest") or {}
        if not manifest_info.get("url"):
            raise ValueError("Пустая ссылка на манифест рантайма")
        if progress is not None:
            progress.set_stage("Java: манифест рантайма", component)
        raw = self.net.get_bytes(manifest_info["url"], token=token)
        files = json.loads(raw.decode("utf-8")).get("files") or {}
        ensure_dir(target)

        items = []
        total = 0
        for name, meta in files.items():
            if (meta.get("type") or "file") != "file":
                continue
            downloads = meta.get("downloads") or {}
            download = downloads.get("raw") or downloads.get("lzma")
            if not download or not download.get("url"):
                continue
            if "lzma" in downloads and not downloads.get("raw"):
                continue
            dest = target / name
            items.append((download, dest))
            total += int(download.get("size") or 0)
        if progress is not None:
            progress.add_total(total)
            progress.set_stage("Java: загрузка рантайма", component)

        for download, dest in items:
            if token is not None:
                token.raise_if_cancelled()
            self.net.download(
                download["url"], dest, sha1=download.get("sha1"), size=download.get("size"),
                on_bytes=(progress.add_done if progress else None), token=token,
            )
        exe = target / "bin" / JAVA_BIN
        if not exe.is_file():
            candidates = list(target.glob(f"*/bin/{JAVA_BIN}"))
            if candidates:
                exe = candidates[0]
        if not exe.is_file():
            raise NetworkError(f"Рантайм скачан, но {JAVA_BIN} не найден")
        if not IS_WINDOWS:
            try:
                exe.chmod(0o755)
            except OSError:
                pass
        return exe

    def _download_adoptium(self, major: int, progress, token) -> Path:
        image = "jdk" if major <= 8 else "jre"
        arch = "x64" if ARCH_OK() else "x86"
        url = ADOPTIUM_URL.format(major=major, os=ADOPTIUM_OS, arch=arch, image=image)
        target = self.paths.runtime_dir(f"adoptium-{major}")
        ensure_dir(target)
        suffix = ".zip" if IS_WINDOWS else ".tar.gz"
        archive = self.paths.cache_dir() / f"adoptium-{major}{suffix}"
        if progress is not None:
            progress.set_stage("Java: загрузка Adoptium", f"Java {major}")
        self.net.download(url, archive, on_bytes=(progress.add_done if progress else None), token=token)
        if progress is not None:
            progress.set_stage("Java: распаковка", f"Java {major}")
        try:
            if str(archive).endswith(".zip"):
                _extract_zip(archive, target)
            else:
                _extract_tar(archive, target)
        finally:
            try:
                archive.unlink()
            except OSError:
                pass
        exe = target / "bin" / JAVA_BIN
        if not exe.is_file():
            candidates = list(target.glob(f"*/bin/{JAVA_BIN}"))
            if not candidates:
                raise NetworkError(f"Adoptium: {JAVA_BIN} не найден после распаковки")
            exe = candidates[0]
        if not IS_WINDOWS:
            try:
                exe.chmod(0o755)
            except OSError:
                pass
        return exe


def ARCH_OK() -> bool:
    from .util import ARCH

    return ARCH in ("x86_64", "arm64")


def _extract_zip(archive: Path, target: Path) -> None:
    with zipfile.ZipFile(archive) as zf:
        names = zf.namelist()
        root = names[0].split("/")[0] if names else ""
        for member in zf.infolist():
            rel = member.filename
            if root and rel.startswith(root + "/"):
                rel = rel[len(root) + 1:]
            if not rel or member.is_dir():
                continue
            out = target / rel
            ensure_dir(out.parent)
            with zf.open(member) as src, open(out, "wb") as dst:
                shutil.copyfileobj(src, dst)


def _extract_tar(archive: Path, target: Path) -> None:
    with tarfile.open(archive, "r:gz") as tf:
        members = tf.getmembers()
        root = members[0].name.split("/")[0] if members else ""
        for member in members:
            rel = member.name
            if root and rel.startswith(root + "/"):
                rel = rel[len(root) + 1:]
            if not rel or member.isdir():
                continue
            if not (member.isfile() or member.issym() or member.islnk()):
                continue
            out = target / rel
            ensure_dir(out.parent)
            source = tf.extractfile(member)
            if source is None:
                continue
            with source as src, open(out, "wb") as dst:
                shutil.copyfileobj(src, dst)
