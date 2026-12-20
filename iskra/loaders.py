"""Установка модовых загрузчиков: Fabric, Quilt, Forge, NeoForge."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from .install import Installer
from .net import NetworkError
from .util import CancelToken, Progress, ensure_dir, remove_tree, write_json

FABRIC_META = "https://meta.fabricmc.net/v2"
QUILT_META = "https://meta.quiltmc.org/v3"
FORGE_PROMOS = "https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json"
FORGE_MAVEN = "https://maven.minecraftforge.net/net/minecraftforge/forge"
NEOFORGE_VERSIONS = "https://maven.neoforged.net/api/maven/versions/releases/net/neoforged/neoforge"
NEOFORGE_MAVEN = "https://maven.neoforged.net/releases/net/neoforged/neoforge"
CREATE_NO_WINDOW = 0x08000000

LOADERS = {
    "vanilla": "Vanilla",
    "fabric": "Fabric",
    "quilt": "Quilt",
    "forge": "Forge",
    "neoforge": "NeoForge",
}


class LoaderError(Exception):
    pass


# --- Fabric / Quilt ------------------------------------------------------
def fabric_loaders(net, game: str, limit: int = 30) -> list[dict]:
    try:
        data = net.get_json(f"{FABRIC_META}/versions/loader/{game}")
    except NetworkError as exc:
        raise LoaderError(f"Fabric недоступен для {game}: {exc}") from exc
    out = []
    for item in data[:limit]:
        loader = item.get("loader") or {}
        if loader.get("version"):
            out.append({"version": loader["version"], "stable": bool(loader.get("stable"))})
    return out


def quilt_loaders(net, game: str, limit: int = 30) -> list[dict]:
    try:
        data = net.get_json(f"{QUILT_META}/versions/loader/{game}")
    except NetworkError as exc:
        raise LoaderError(f"Quilt недоступен для {game}: {exc}") from exc
    out = []
    for item in data[:limit]:
        loader = item.get("loader") or {}
        if loader.get("version"):
            out.append({"version": loader["version"], "stable": True})
    return out


def _install_profile(meta, net, paths, game: str, loader_version: str, kind: str,
                     progress: Progress, token: CancelToken) -> str:
    if kind == "fabric":
        url = f"{FABRIC_META}/versions/loader/{game}/{loader_version}/profile/json"
    else:
        url = f"{QUILT_META}/versions/loader/{game}/{loader_version}/profile/json"
    try:
        profile = net.get_json(url)
    except NetworkError as exc:
        raise LoaderError(f"Не удалось получить профиль {kind}: {exc}") from exc
    profile_id = str(profile.get("id") or f"{kind}-loader-{loader_version}-{game}")
    profile["id"] = profile_id
    profile["inheritsFrom"] = game
    meta.save_version_json(profile_id, profile)
    progress.set_stage(f"{LOADERS[kind]}: установка библиотек", profile_id)
    Installer(meta, paths, net).install(profile_id, progress, token)
    return profile_id


def install_fabric(meta, net, paths, game: str, loader_version: str,
                   progress: Progress, token: CancelToken) -> str:
    return _install_profile(meta, net, paths, game, loader_version, "fabric", progress, token)


def install_quilt(meta, net, paths, game: str, loader_version: str,
                  progress: Progress, token: CancelToken) -> str:
    return _install_profile(meta, net, paths, game, loader_version, "quilt", progress, token)


# --- Forge / NeoForge ----------------------------------------------------
def forge_versions(net, game: str) -> list[str]:
    try:
        promos = (net.get_json(FORGE_PROMOS) or {}).get("promos") or {}
    except NetworkError:
        return []
    seen: list[str] = []
    for suffix in ("recommended", "latest"):
        value = promos.get(f"{game}-{suffix}")
        if value and value not in seen:
            seen.append(value)
    return seen


def neoforge_versions(net, game: str) -> list[str]:
    parts = game.split(".")
    if len(parts) < 2:
        return []
    prefix = ".".join(parts[1:]) + "."
    try:
        data = net.get_json(NEOFORGE_VERSIONS)
    except NetworkError:
        return []
    versions = [str(item) for item in (data.get("versions") or []) if str(item).startswith(prefix)]
    versions.sort(key=lambda value: [int(p) if p.isdigit() else 0 for p in value.replace("-", ".").split(".")],
                  reverse=True)
    return versions


def _run_installer(java_path: str, installer: Path, cwd: Path, progress: Progress,
                   token: CancelToken) -> None:
    cmd = [java_path, "-jar", str(installer), "--installClient", str(cwd)]
    progress.set_stage("Загрузчик: работа установщика", installer.name)
    proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            stdin=subprocess.DEVNULL, text=True, encoding="utf-8",
                            errors="replace", creationflags=CREATE_NO_WINDOW)
    assert proc.stdout is not None
    for line in proc.stdout:
        token.raise_if_cancelled()
        text = line.strip()
        if text:
            progress.set_stage("Загрузчик: установка", text[:120])
    code = proc.wait()
    if code != 0:
        raise LoaderError(f"Установщик завершился с кодом {code}")


def _merge_installer_output(work: Path, paths) -> str | None:
    fake = work / ".minecraft"
    produced = None
    versions_dir = fake / "versions"
    if versions_dir.is_dir():
        for child in versions_dir.iterdir():
            if child.is_dir() and not child.name.startswith("."):
                target = paths.version_dir(child.name)
                if target.resolve() != child.resolve():
                    ensure_dir(target)
                    shutil.copytree(child, target, dirs_exist_ok=True)
                produced = child.name
    libs_dir = fake / "libraries"
    if libs_dir.is_dir():
        target_libs = paths.libraries_dir()
        ensure_dir(target_libs)
        shutil.copytree(libs_dir, target_libs, dirs_exist_ok=True)
    return produced


def _prepare_fake_minecraft(work: Path, game: str, paths) -> Path:
    fake = work / ".minecraft"
    ensure_dir(fake / "versions" / game)
    src_json = paths.version_json(game)
    if src_json.is_file():
        shutil.copy2(src_json, fake / "versions" / game / f"{game}.json")
    write_json(fake / "launcher_profiles.json", {
        "profiles": {}, "selectedProfile": "", "clientToken": "",
        "launcherVersion": {"name": "iskra"},
    })
    ensure_dir(fake / "libraries")
    return fake


def install_forge(meta, net, paths, game: str, forge_version: str, java_path: str,
                  progress: Progress, token: CancelToken) -> str:
    Installer(meta, paths, net).install(game, progress, token)
    full = f"{game}-{forge_version}"
    url = f"{FORGE_MAVEN}/{full}/forge-{full}-installer.jar"
    work = paths.cache_dir() / f"forge-install-{full}"
    remove_tree(work)
    ensure_dir(work)
    installer = work / "installer.jar"
    progress.set_stage("Загрузчик: скачивание Forge", full)
    net.download(url, installer, token=token)
    fake = _prepare_fake_minecraft(work, game, paths)
    _run_installer(java_path, installer, fake, progress, token)
    produced = _merge_installer_output(work, paths)
    if not produced:
        raise LoaderError("Установщик Forge не создал профиль версии")
    version_id = produced
    if not paths.version_json(version_id).is_file():
        for candidate in paths.local_versions():
            if candidate.startswith(game) and "forge" in candidate.lower():
                version_id = candidate
    if not paths.version_json(version_id).is_file():
        raise LoaderError("Не найден JSON установленной версии Forge")
    progress.set_stage("Загрузчик: проверка файлов", version_id)
    Installer(meta, paths, net).install(version_id, progress, token)
    remove_tree(work)
    return version_id


def install_neoforge(meta, net, paths, game: str, neo_version: str, java_path: str,
                     progress: Progress, token: CancelToken) -> str:
    Installer(meta, paths, net).install(game, progress, token)
    url = f"{NEOFORGE_MAVEN}/{neo_version}/neoforge-{neo_version}-installer.jar"
    work = paths.cache_dir() / f"neoforge-install-{neo_version}"
    remove_tree(work)
    ensure_dir(work)
    installer = work / "installer.jar"
    progress.set_stage("Загрузчик: скачивание NeoForge", neo_version)
    net.download(url, installer, token=token)
    fake = _prepare_fake_minecraft(work, game, paths)
    _run_installer(java_path, installer, fake, progress, token)
    produced = _merge_installer_output(work, paths)
    if not produced:
        raise LoaderError("Установщик NeoForge не создал профиль версии")
    version_id = produced
    progress.set_stage("Загрузчик: проверка файлов", version_id)
    Installer(meta, paths, net).install(version_id, progress, token)
    remove_tree(work)
    return version_id
