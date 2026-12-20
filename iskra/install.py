"""Установка версий: клиент, библиотеки, нативы, ресурсы, конфиг логов."""

from __future__ import annotations

import os
import shutil
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from .meta import ResolvedVersion, VersionMeta, features
from .net import NetworkError
from .util import (ARCH, OS_NAME, Cancelled, CancelToken, Progress, ensure_dir, file_matches,
                   read_json, remove_tree, write_json)

WORKERS = 16
ASSET_BASE = "https://resources.download.minecraft.net/"


class Downloader:
    """Параллельная загрузка списка файлов с проверкой sha1."""

    def __init__(self, net, progress: Progress, token: CancelToken | None = None, workers: int = WORKERS) -> None:
        self.net = net
        self.progress = progress
        self.token = token
        self.workers = workers

    def run(self, items: list[tuple], stage: str = "") -> None:
        if not items:
            return
        if stage:
            self.progress.set_stage(stage)
        self.progress.add_total(sum(int(item[3] or 0) for item in items))
        errors: list[tuple[str, Exception]] = []
        stop = threading.Event()

        def work(item):
            if stop.is_set():
                return
            url, dest, sha1, size = item
            try:
                if self.token is not None:
                    self.token.raise_if_cancelled()
                dest_path = Path(dest)
                if sha1 and dest_path.exists() and file_matches(dest_path, sha1, size):
                    self.progress.add_done(int(size or 0))
                    return
                self.net.download(url, dest_path, sha1=sha1, size=size,
                                  on_bytes=self.progress.add_done, token=self.token)
            except Cancelled:
                stop.set()
                raise
            except Exception as exc:  # noqa: BLE001
                stop.set()
                errors.append((url, exc))

        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            futures = [pool.submit(work, item) for item in items]
            for future in as_completed(futures):
                try:
                    future.result()
                except Cancelled:
                    raise
                except Exception:  # noqa: BLE001
                    pass
        if errors:
            url, exc = errors[0]
            raise NetworkError(f"Не удалось скачать {len(errors)} файл(ов), напр. {url}: {exc}")


class Installer:
    def __init__(self, meta: VersionMeta, paths, net) -> None:
        self.meta = meta
        self.paths = paths
        self.net = net

    # --- публичный API ---------------------------------------------------
    def install(self, vid: str, progress: Progress | None = None,
                token: CancelToken | None = None, force: bool = False) -> ResolvedVersion:
        progress = progress or Progress()
        token = token or CancelToken()
        resolved = self.meta.resolve(vid, features())
        chain = self.meta.chain(vid)
        base_id = str(chain[-1].get("id") or vid)
        setattr(resolved, "base_id", base_id)

        if base_id != vid:
            progress.set_stage("Базовая версия", base_id)
            self.install(base_id, progress, token, force=force)

        marker = self.paths.version_dir(vid) / ".installed"
        if not force and marker.is_file() and self._looks_complete(resolved, base_id):
            progress.emit(force=True)
            return resolved

        # 1. клиентский jar
        client = resolved.client_download
        if client:
            dest = self.paths.client_jar(base_id)
            size = int(client.get("size") or 0)
            progress.set_stage("Клиент игры", base_id)
            progress.add_total(size)
            if dest.exists() and file_matches(dest, client.get("sha1"), size):
                progress.add_done(size)
            else:
                self.net.download(client["url"], dest, sha1=client.get("sha1"), size=size,
                                  on_bytes=progress.add_done, token=token)

        # 2. библиотеки
        lib_items = [
            (lib.url, self.paths.library_file(lib.path), lib.sha1, lib.size)
            for lib in resolved.libraries
        ]
        Downloader(self.net, progress, token).run(lib_items, "Библиотеки")

        # 3. натив-библиотеки (старого формата)
        self._install_natives(resolved, progress, token)

        # 4. ресурсы
        object_count = self._install_assets(resolved, progress, token)

        # 5. конфиг логирования log4j
        self._install_logging(resolved, token)

        # 6. маркер установки
        ensure_dir(self.paths.version_dir(vid))
        write_json(marker, {
            "id": vid,
            "base": base_id,
            "time": time.time(),
            "libraries": len(resolved.libraries),
            "objects": object_count,
        })
        progress.emit(force=True)
        return resolved

    # --- вспомогательное -------------------------------------------------
    def _looks_complete(self, resolved: ResolvedVersion, base_id: str) -> bool:
        client = resolved.client_download
        if client and not self.paths.client_jar(base_id).is_file():
            return False
        index_id = str((resolved.asset_index or {}).get("id") or resolved.assets_id)
        if resolved.asset_index.get("url") and not self.paths.asset_index_file(index_id).is_file():
            return False
        if resolved.natives and not (self.paths.natives_dir(resolved.id) / ".complete").is_file():
            return False
        return True

    def _install_natives(self, resolved: ResolvedVersion, progress: Progress,
                         token: CancelToken) -> None:
        if not resolved.natives:
            return
        natives_dir = self.paths.natives_dir(resolved.id)
        marker = natives_dir / ".complete"
        signature = "|".join(sorted(f"{item.path}:{item.sha1 or ''}" for item in resolved.natives))
        if marker.is_file():
            try:
                if marker.read_text(encoding="utf-8") == signature:
                    return
            except OSError:
                pass
        items = [(item.url, self.paths.library_file(item.path), item.sha1, item.size)
                 for item in resolved.natives]
        Downloader(self.net, progress, token).run(items, "Натив-библиотеки")
        progress.set_stage("Распаковка нативов")
        remove_tree(natives_dir)
        ensure_dir(natives_dir)
        for item in resolved.natives:
            jar = self.paths.library_file(item.path)
            if not jar.is_file():
                continue
            try:
                with zipfile.ZipFile(jar) as zf:
                    excludes = list(((item.extract or {}).get("exclude")) or ["META-INF/"])
                    for member in zf.namelist():
                        if member.endswith("/"):
                            continue
                        if any(member.startswith(prefix) for prefix in excludes):
                            continue
                        target = natives_dir / member
                        ensure_dir(target.parent)
                        with zf.open(member) as src, open(target, "wb") as dst:
                            shutil.copyfileobj(src, dst)
            except (zipfile.BadZipFile, OSError):
                continue
        marker.write_text(signature, encoding="utf-8")

    def _install_assets(self, resolved: ResolvedVersion, progress: Progress,
                        token: CancelToken) -> int:
        index_info = resolved.asset_index or {}
        index_id = str(index_info.get("id") or resolved.assets_id)
        index_file = self.paths.asset_index_file(index_id)
        progress.set_stage("Ресурсы", f"индекс {index_id}")
        if index_info.get("url"):
            size = int(index_info.get("size") or 0)
            progress.add_total(size)
            if index_file.is_file() and file_matches(index_file, index_info.get("sha1"), size):
                progress.add_done(size)
            else:
                self.net.download(index_info["url"], index_file, sha1=index_info.get("sha1"),
                                  size=size, on_bytes=progress.add_done, token=token)
        if not index_file.is_file():
            return 0
        index = read_json(index_file, {}) or {}
        objects = index.get("objects") or {}
        items = []
        seen = set()
        for _name, info in objects.items():
            sha1 = (info or {}).get("hash")
            if not sha1 or sha1 in seen:
                continue
            seen.add(sha1)
            items.append((f"{ASSET_BASE}{sha1[:2]}/{sha1}", self.paths.asset_object(sha1),
                          sha1, int(info.get("size") or 0)))
        Downloader(self.net, progress, token).run(items, "Ресурсы")
        if index.get("virtual"):
            self._build_virtual_assets(index_id, objects)
        return len(objects)

    def _build_virtual_assets(self, index_id: str, objects: dict) -> None:
        virtual = self.paths.virtual_assets_dir(index_id)
        marker = virtual / ".complete"
        if marker.is_file():
            return
        ensure_dir(virtual)
        for name, info in objects.items():
            sha1 = (info or {}).get("hash")
            if not sha1:
                continue
            src = self.paths.asset_object(sha1)
            dst = virtual / name
            if dst.is_file():
                continue
            ensure_dir(dst.parent)
            try:
                os.link(src, dst)
            except OSError:
                try:
                    shutil.copy2(src, dst)
                except OSError:
                    continue
        marker.write_text("ok", encoding="utf-8")

    def _install_logging(self, resolved: ResolvedVersion, token: CancelToken) -> None:
        client = (resolved.logging or {}).get("client") or {}
        file_info = client.get("file") or {}
        if not file_info.get("url"):
            return
        target = self.paths.version_log_config(resolved.id)
        try:
            self.net.download(file_info["url"], target, sha1=file_info.get("sha1"),
                              size=file_info.get("size"), token=token)
        except NetworkError:
            pass


def ensure_legacy_resources(resolved: ResolvedVersion, game_dir: Path, paths) -> None:
    """Копирует объекты в <game>/resources для очень старых версий (map_to_resources)."""
    index_info = resolved.asset_index or {}
    index_id = str(index_info.get("id") or resolved.assets_id)
    index = read_json(paths.asset_index_file(index_id), {}) or {}
    if not index.get("map_to_resources"):
        return
    target_dir = paths.legacy_resources_dir(game_dir)
    marker = target_dir / ".complete"
    if marker.is_file():
        return
    for name, info in (index.get("objects") or {}).items():
        sha1 = (info or {}).get("hash")
        if not sha1:
            continue
        src = paths.asset_object(sha1)
        dst = target_dir / name
        if not src.is_file():
            continue
        ensure_dir(dst.parent)
        try:
            shutil.copy2(src, dst)
        except OSError:
            continue
    marker.write_text("ok", encoding="utf-8")
