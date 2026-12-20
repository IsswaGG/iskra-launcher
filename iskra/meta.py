"""Метаданные версий: манифест Mojang, JSON версии, inheritsFrom, правила ОС."""

from __future__ import annotations

import re
import time
from pathlib import Path

from .net import NetworkError
from .util import ARCH, OS_NAME, ensure_dir, maven_path, read_json, write_json

MANIFEST_URL = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
DEFAULT_LIBRARY_BASE = "https://libraries.minecraft.net/"
MANIFEST_TTL = 30 * 60
WINDOWS_VERSION = "10.0"


class VersionError(Exception):
    pass


def features(custom_resolution: bool = False) -> dict:
    return {
        "is_demo_user": False,
        "has_custom_resolution": bool(custom_resolution),
        "has_quick_plays_support": False,
        "is_quick_play_singleplayer": False,
        "is_quick_play_multiplayer": False,
        "is_quick_play_realms": False,
    }


def _rule_matches(rule: dict, feats: dict) -> bool:
    os_info = rule.get("os") or {}
    if os_info:
        name = os_info.get("name")
        if name and name != OS_NAME:
            return False
        arch = os_info.get("arch")
        if arch and arch != ARCH:
            return False
        version = os_info.get("version")
        if version and OS_NAME == "windows":
            try:
                if not re.search(version, WINDOWS_VERSION):
                    return False
            except re.error:
                return False
    rule_feats = rule.get("features")
    if rule_feats:
        for key, expected in rule_feats.items():
            if bool(feats.get(key, False)) != bool(expected):
                return False
    return True


def allowed_by_rules(rules, feats: dict) -> bool:
    if not rules:
        return True
    result = False
    for rule in rules:
        if _rule_matches(rule, feats):
            result = rule.get("action") == "allow"
    return result


def library_key(name: str) -> tuple:
    """Ключ библиотеки без версии: group:artifact[:classifier]."""
    base = name.split("@", 1)[0]
    parts = base.split(":")
    group = parts[0] if parts else ""
    artifact = parts[1] if len(parts) > 1 else ""
    classifier = parts[3] if len(parts) > 3 else ""
    return group, artifact, classifier


class LibFile:
    """Файл библиотеки: артефакт в classpath или архив нативов."""

    __slots__ = ("name", "path", "url", "sha1", "size", "native", "extract")

    def __init__(self, name, path, url, sha1=None, size=None, native=False, extract=None):
        self.name = name
        self.path = path
        self.url = url
        self.sha1 = sha1
        self.size = size
        self.native = native
        self.extract = extract

    @property
    def dest(self) -> Path:
        return Path(self.path)

    def __repr__(self) -> str:  # pragma: no cover
        return f"LibFile({self.path})"


class ResolvedVersion:
    def __init__(self, raw: dict, libraries: list, natives: list) -> None:
        self.raw = raw
        self.id = raw.get("id", "?")
        self.type = raw.get("type", "release")
        self.main_class = raw.get("mainClass", "net.minecraft.client.main.Main")
        self.arguments = raw.get("arguments") or {}
        self.minecraft_arguments = raw.get("minecraftArguments")
        self.libraries = libraries
        self.natives = natives
        self.asset_index = raw.get("assetIndex") or {}
        self.assets_id = str(raw.get("assets") or self.asset_index.get("id") or "legacy")
        self.downloads = raw.get("downloads") or {}
        self.java_version = raw.get("javaVersion") or {}
        self.logging = raw.get("logging") or {}
        self.jar_id = str(raw.get("jar") or self.id)
        self.release_time = raw.get("releaseTime", "")

    @property
    def java_major(self) -> int:
        try:
            return int(self.java_version.get("majorVersion") or 8)
        except (TypeError, ValueError):
            return 8

    @property
    def client_download(self) -> dict | None:
        client = self.downloads.get("client")
        if client and client.get("url"):
            return client
        return None

    @property
    def assets_total_size(self) -> int:
        return int(self.asset_index.get("totalSize") or 0)


class VersionMeta:
    def __init__(self, net, paths) -> None:
        self.net = net
        self.paths = paths
        self._manifest: dict | None = None

    # --- манифест -----------------------------------------------------
    def manifest(self, force: bool = False) -> dict:
        if self._manifest is not None and not force:
            return self._manifest
        cache_file = self.paths.cache_dir() / "version_manifest_v2.json"
        cached = read_json(cache_file, None)
        fresh = isinstance(cached, dict) and (time.time() - float(cached.get("fetched") or 0)) < MANIFEST_TTL
        if fresh and not force and cached.get("data"):
            self._manifest = cached["data"]
            return self._manifest
        try:
            data = self.net.get_json(MANIFEST_URL)
        except NetworkError:
            if isinstance(cached, dict) and cached.get("data"):
                self._manifest = cached["data"]
                return self._manifest
            raise
        self._manifest = data
        write_json(cache_file, {"fetched": time.time(), "data": data})
        return data

    def versions(self, force: bool = False) -> list[dict]:
        return list(self.manifest(force).get("versions") or [])

    def latest(self, force: bool = False) -> dict:
        return dict(self.manifest(force).get("latest") or {})

    def entry(self, vid: str) -> dict | None:
        for item in self.versions():
            if item.get("id") == vid:
                return item
        return None

    # --- json версии ---------------------------------------------------
    def local_versions(self) -> list[str]:
        out = []
        base = self.paths.versions_dir()
        if base.is_dir():
            for child in base.iterdir():
                if child.is_dir() and (child / f"{child.name}.json").is_file():
                    out.append(child.name)
        return sorted(out)

    def is_installed(self, vid: str) -> bool:
        return self.paths.version_json(vid).is_file() and (self.paths.version_dir(vid) / ".installed").is_file()

    def version_json(self, vid: str) -> dict:
        local = self.paths.version_json(vid)
        data = read_json(local, None)
        if isinstance(data, dict):
            return data
        entry = self.entry(vid)
        if not entry:
            raise VersionError(f"Версия {vid} не найдена в манифесте Mojang")
        raw = self.net.get_json(entry["url"])
        if not isinstance(raw, dict) or "id" not in raw:
            raise VersionError(f"Некорректный JSON версии {vid}")
        self.save_version_json(vid, raw)
        return raw

    def save_version_json(self, vid: str, data: dict) -> None:
        ensure_dir(self.paths.version_dir(vid))
        write_json(self.paths.version_json(vid), data)

    # --- разрешение (наследование) -------------------------------------
    def chain(self, vid: str) -> list[dict]:
        chain: list[dict] = []
        seen = set()
        current = vid
        while current:
            if current in seen:
                raise VersionError(f"Циклическое наследование версии {vid}")
            seen.add(current)
            raw = self.version_json(current)
            chain.append(raw)
            parent = raw.get("inheritsFrom")
            current = parent if parent else None
        return chain

    def resolve(self, vid: str, feats: dict | None = None) -> ResolvedVersion:
        feats = feats if feats is not None else features()
        chain = self.chain(vid)
        merged: dict = {}
        libraries: list[dict] = []
        arguments = {"game": [], "jvm": []}
        minecraft_arguments = None

        for raw in reversed(chain):  # от базовой к дочерней
            for key in ("id", "type", "mainClass", "assets", "assetIndex", "downloads",
                        "javaVersion", "logging", "releaseTime", "time", "jar",
                        "minimumLauncherVersion", "complianceLevel"):
                if key in raw and raw[key] is not None:
                    merged[key] = raw[key]
            libraries = list(raw.get("libraries") or []) + libraries
            args = raw.get("arguments") or {}
            if isinstance(args, dict):
                arguments["game"] = list(arguments["game"]) + list(args.get("game") or [])
                arguments["jvm"] = list(arguments["jvm"]) + list(args.get("jvm") or [])
            if raw.get("minecraftArguments"):
                minecraft_arguments = raw["minecraftArguments"]

        if minecraft_arguments:
            merged["minecraftArguments"] = minecraft_arguments
        else:
            merged["arguments"] = arguments
        merged["libraries"] = libraries

        filtered: list[LibFile] = []
        natives: list[LibFile] = []
        seen_paths = set()
        seen_libs = set()
        for lib in libraries:
            key = library_key(str(lib.get("name") or ""))
            if key in seen_libs:
                continue
            seen_libs.add(key)
            for item in self.library_files(lib, feats):
                if item.path in seen_paths:
                    continue
                seen_paths.add(item.path)
                (natives if item.native else filtered).append(item)
        merged["libraries"] = [
            {"name": item.name, "path": item.path, "url": item.url, "sha1": item.sha1, "size": item.size}
            for item in filtered
        ]
        return ResolvedVersion(merged, filtered, natives)

    # --- библиотеки -----------------------------------------------------
    def library_files(self, lib: dict, feats: dict) -> list[LibFile]:
        if not allowed_by_rules(lib.get("rules"), feats):
            return []
        name = lib.get("name") or ""
        downloads = lib.get("downloads") or {}
        base_url = (lib.get("url") or "").strip()
        result: list[LibFile] = []
        native_map = lib.get("natives") or {}
        native_key = native_map.get(OS_NAME) if isinstance(native_map, dict) else None

        artifact = downloads.get("artifact")
        if artifact and artifact.get("url"):
            result.append(LibFile(name, artifact.get("path") or maven_path(name),
                                  artifact["url"], artifact.get("sha1"), artifact.get("size")))
        elif artifact and artifact.get("path"):
            result.append(LibFile(name, artifact["path"],
                                  (base_url or DEFAULT_LIBRARY_BASE).rstrip("/") + "/" + artifact["path"],
                                  artifact.get("sha1"), artifact.get("size")))
        elif not downloads.get("classifiers") and not native_key:
            # библиотеки без downloads (Fabric/Quilt/Forge) — собираем путь по maven-координатам
            rel = maven_path(name) if name.count(":") >= 2 else ""
            if rel:
                result.append(LibFile(name, rel, (base_url or DEFAULT_LIBRARY_BASE).rstrip("/") + "/" + rel))
        if native_key:
            classifier = str(native_key).replace("${arch}", "64" if ARCH == "x86_64" else "32")
            cls = (downloads.get("classifiers") or {}).get(classifier)
            if cls and cls.get("url"):
                result.append(LibFile(name, cls.get("path") or maven_path(f"{name}:{classifier}"),
                                      cls["url"], cls.get("sha1"), cls.get("size"),
                                      native=True, extract=lib.get("extract")))
            elif name.count(":") >= 2:
                rel = maven_path(f"{name}:{classifier}")
                result.append(LibFile(name, rel, (base_url or DEFAULT_LIBRARY_BASE).rstrip("/") + "/" + rel,
                                      None, None, native=True, extract=lib.get("extract")))
        return result
