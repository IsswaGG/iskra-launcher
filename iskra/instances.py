"""Сборки (инстансы): данные, моды, импорт/экспорт .mrpack."""

from __future__ import annotations

import re

import hashlib
import json
import os
import subprocess
import shutil
import time
import uuid as _uuid
import zipfile
from pathlib import Path

from .util import ensure_dir, read_json, remove_tree, safe_name, sha1_file, write_json, translit

INSTANCE_FILE = "instance.json"
MOD_SUFFIX = ".jar"
DISABLED_SUFFIX = ".disabled"


class InstanceError(Exception):
    pass


class Instance:
    def __init__(self, data: dict, root: Path) -> None:
        self.data = data
        self.root = Path(root)

    # --- свойства ------------------------------------------------------
    @property
    def id(self) -> str:
        return str(self.data.get("id", ""))

    @property
    def name(self) -> str:
        return str(self.data.get("name", "Сборка"))

    @name.setter
    def name(self, value: str) -> None:
        self.data["name"] = value

    @property
    def mc_version(self) -> str:
        return str(self.data.get("mc_version", ""))

    @property
    def loader(self) -> str:
        return str(self.data.get("loader", "vanilla"))

    @property
    def loader_version(self) -> str:
        return str(self.data.get("loader_version", ""))

    @property
    def version_id(self) -> str:
        return str(self.data.get("version_id") or self.mc_version)

    @property
    def account_uuid(self) -> str:
        return str(self.data.get("account_uuid") or "")

    @account_uuid.setter
    def account_uuid(self, value: str) -> None:
        self.data["account_uuid"] = str(value or "")

    @property
    def game_dir(self) -> Path:
        return self.root

    @property
    def mods_dir(self) -> Path:
        return self.root / "mods"

    @property
    def last_played(self) -> float:
        return float(self.data.get("last_played") or 0)

    def touch(self) -> None:
        self.data["last_played"] = time.time()
        self.save()

    def save(self) -> None:
        write_json(self.root / INSTANCE_FILE, self.data)

    # --- моды -----------------------------------------------------------
    def list_mods(self) -> list[dict]:
        mods: list[dict] = []
        mods_dir = self.mods_dir
        if not mods_dir.is_dir():
            return mods
        for path in sorted(mods_dir.iterdir()):
            if not path.is_file():
                continue
            enabled = path.name.endswith(MOD_SUFFIX) and not path.name.endswith(MOD_SUFFIX + DISABLED_SUFFIX)
            disabled = path.name.endswith(MOD_SUFFIX + DISABLED_SUFFIX)
            if not (enabled or disabled):
                continue
            try:
                size = path.stat().st_size
            except OSError:
                size = 0
            name = path.name[: -len(DISABLED_SUFFIX)] if disabled else path.name
            mods.append({"file": path.name, "name": name, "path": path,
                         "enabled": enabled, "size": size})
        return mods

    def set_mod_enabled(self, filename: str, enabled: bool) -> None:
        path = self.mods_dir / filename
        if not path.is_file():
            raise InstanceError(f"Файл {filename} не найден")
        if enabled and path.name.endswith(DISABLED_SUFFIX):
            target = self.mods_dir / path.name[: -len(DISABLED_SUFFIX)]
        elif not enabled and path.name.endswith(MOD_SUFFIX) and not path.name.endswith(DISABLED_SUFFIX):
            target = self.mods_dir / (path.name + DISABLED_SUFFIX)
        else:
            return
        if target.exists():
            raise InstanceError(f"Файл {target.name} уже существует")
        path.rename(target)

    def add_mod_file(self, source) -> Path:
        source = Path(source)
        if not source.is_file() or source.suffix.lower() != ".jar":
            raise InstanceError("Нужен файл .jar")
        ensure_dir(self.mods_dir)
        target = self.mods_dir / source.name
        if target.exists():
            target = self.mods_dir / f"{source.stem}-{int(time.time())}{source.suffix}"
        shutil.copy2(source, target)
        return target

    def delete_mod(self, filename: str) -> None:
        path = self.mods_dir / filename
        if path.is_file():
            path.unlink()


class InstanceManager:
    def __init__(self, paths) -> None:
        self.paths = paths

    def list(self) -> list[Instance]:
        out: list[Instance] = []
        base = self.paths.instances_dir()
        if not base.is_dir():
            return out
        for child in base.iterdir():
            if not child.is_dir():
                continue
            data = read_json(child / INSTANCE_FILE, None)
            if isinstance(data, dict):
                data.setdefault("id", child.name)
                out.append(Instance(data, child))
        out.sort(key=lambda item: item.last_played, reverse=True)
        return out

    def get(self, iid: str) -> Instance | None:
        for item in self.list():
            if item.id == iid:
                return item
        return None

    def create(self, name: str, mc_version: str, loader: str = "vanilla",
               loader_version: str = "", version_id: str = "") -> Instance:
        base_id = _slug(name) or f"instance-{int(time.time())}"
        iid = base_id
        while self.paths.instance_dir(iid).exists():
            iid = f"{base_id}-{_uuid.uuid4().hex[:4]}"
        root = self.paths.instance_dir(iid)
        ensure_dir(root)
        ensure_dir(root / "mods")
        ensure_dir(root / "saves")
        ensure_dir(root / "resourcepacks")
        ensure_dir(root / "shaderpacks")
        data = {
            "id": iid,
            "name": name.strip() or "Новая сборка",
            "mc_version": mc_version,
            "loader": loader,
            "loader_version": loader_version,
            "version_id": version_id or mc_version,
            "created": time.time(),
            "last_played": 0,
            "icon": "",
            "ram_max_mb": 0,
            "jvm_args": "",
        }
        instance = Instance(data, root)
        instance.save()
        write_json(root / "instance.json", data)
        return instance

    def normalize_ids(self) -> int:
        """Переименовывает папки сборок с кириллицей в латиницу (нужно Fabric)."""
        renamed = 0
        for instance in self.list():
            if instance.id.isascii():
                continue
            base_id = _slug(instance.name) or f"instance-{int(instance.data.get('created') or 0)}"
            new_id = base_id
            suffix = 2
            while self.paths.instance_dir(new_id).exists():
                new_id = f"{base_id}-{suffix}"
                suffix += 1
            target = self.paths.instance_dir(new_id)
            try:
                instance.root.rename(target)
            except OSError:
                continue
            instance.data["id"] = new_id
            instance.root = target
            instance.save()
            write_json(target / "instance.json", instance.data)
            renamed += 1
        return renamed

    def delete(self, iid: str) -> None:
        instance = self.get(iid)
        if instance is None:
            return
        remove_tree(instance.root)

    def duplicate(self, iid: str) -> Instance | None:
        source = self.get(iid)
        if source is None:
            return None
        copy = self.create(f"{source.name} (копия)", source.mc_version, source.loader,
                           source.loader_version, source.version_id)
        for item in source.root.iterdir():
            if item.name in ("instance.json",):
                continue
            target = copy.root / item.name
            if item.is_dir():
                shutil.copytree(item, target, dirs_exist_ok=True)
            else:
                shutil.copy2(item, target)
        copy.data["ram_max_mb"] = source.data.get("ram_max_mb", 0)
        copy.data["jvm_args"] = source.data.get("jvm_args", "")
        copy.data["icon"] = source.data.get("icon", "")
        copy.save()
        return copy


def _slug(name: str) -> str:
    value = safe_name(translit(name)).lower()
    value = re.sub(r"\s+", "-", value)
    return "".join(ch for ch in value if ch.isascii() and (ch.isalnum() or ch in "-_"))[:40]


# --- Modrinth .mrpack ----------------------------------------------------
def loader_from_dependencies(deps: dict) -> tuple[str, str]:
    deps = deps or {}
    for key, kind in (("fabric-loader", "fabric"), ("quilt-loader", "quilt"),
                      ("neoforge", "neoforge"), ("forge", "forge")):
        if deps.get(key):
            return kind, str(deps[key])
    return "vanilla", ""


def read_mrpack_index(archive: Path) -> dict:
    with zipfile.ZipFile(archive) as zf:
        try:
            raw = zf.read("modrinth.index.json")
        except KeyError as exc:
            raise InstanceError("Это не .mrpack: нет modrinth.index.json") from exc
    return json.loads(raw.decode("utf-8"))


def extract_mrpack_overrides(archive: Path, target: Path) -> int:
    count = 0
    with zipfile.ZipFile(archive) as zf:
        for member in zf.infolist():
            name = member.filename
            for prefix in ("overrides/", "client-overrides/"):
                if not name.startswith(prefix):
                    continue
                rel = name[len(prefix):]
                if not rel or rel.endswith("/") or ".." in Path(rel).parts:
                    continue
                dest = target / rel
                ensure_dir(dest.parent)
                with zf.open(member) as src, open(dest, "wb") as dst:
                    shutil.copyfileobj(src, dst)
                count += 1
    return count


def mrpack_files(index: dict) -> list[dict]:
    out = []
    for item in index.get("files") or []:
        path = str(item.get("path") or "")
        if not path or ".." in Path(path).parts:
            continue
        env = item.get("env") or {}
        if env.get("client") == "unsupported":
            continue
        downloads = item.get("downloads") or []
        if not downloads:
            continue
        hashes = item.get("hashes") or {}
        out.append({
            "path": path,
            "url": downloads[0],
            "sha1": hashes.get("sha1") or "",
            "sha512": hashes.get("sha512") or "",
        })
    return out


def export_mrpack(instance: Instance, destination: Path) -> Path:
    destination = Path(destination)
    if destination.suffix.lower() != ".mrpack":
        destination = destination.with_suffix(".mrpack")
    dependencies = {"minecraft": instance.mc_version}
    if instance.loader == "fabric":
        dependencies["fabric-loader"] = instance.loader_version
    elif instance.loader == "quilt":
        dependencies["quilt-loader"] = instance.loader_version
    elif instance.loader == "forge":
        dependencies["forge"] = instance.loader_version
    elif instance.loader == "neoforge":
        dependencies["neoforge"] = instance.loader_version
    index = {
        "formatVersion": 1,
        "game": "minecraft",
        "versionId": "1.0.0",
        "name": instance.name,
        "summary": f"Сборка {instance.name}",
        "files": [],
        "dependencies": dependencies,
    }
    ensure_dir(destination.parent)
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("modrinth.index.json", json.dumps(index, ensure_ascii=False, indent=2))
        for mod in instance.list_mods():
            if not mod["enabled"]:
                continue
            arc = f"overrides/mods/{mod['name']}"
            zf.write(mod["path"], arc)
        cfg = instance.root / "config"
        if cfg.is_dir():
            for path in cfg.rglob("*"):
                if path.is_file():
                    zf.write(path, f"overrides/config/{path.relative_to(cfg)}")
    return destination


def file_hashes(path: Path) -> tuple[str, str]:
    sha1 = hashlib.sha1()
    sha512 = hashlib.sha512()
    with open(path, "rb") as fh:
        while True:
            block = fh.read(1 << 20)
            if not block:
                break
            sha1.update(block)
            sha512.update(block)
    return sha1.hexdigest(), sha512.hexdigest()


def prepare_session_dir(instance: "Instance", account: dict) -> Path:
    """Отдельная папка игры для второго клиента той же сборки.

    Моды, конфиги и ресурспаки подключаются ссылками (общие), а миры,
    options.txt и логи у каждого ника свои — иначе клиенты мешают друг другу.
    """
    base = instance.root / ".sessions" / _slug(str(account.get("name") or "player"))
    ensure_dir(base)
    for name in ("mods", "config", "resourcepacks", "shaderpacks", "defaultconfigs"):
        source = instance.root / name
        target = base / name
        if source.is_dir() and not target.exists():
            _link_dir(source, target)
    for name in ("options.txt", "servers.dat"):
        source = instance.root / name
        target = base / name
        if source.is_file() and not target.exists():
            try:
                shutil.copy2(source, target)
            except OSError:
                pass
    return base


def _link_dir(source: Path, target: Path) -> None:
    try:
        os.symlink(source, target, target_is_directory=True)
        return
    except OSError:
        pass
    try:
        subprocess.run(["cmd", "/c", "mklink", "/J", str(target), str(source)],
                       capture_output=True, check=True, creationflags=0x08000000)
        return
    except Exception:  # noqa: BLE001
        pass
    try:
        shutil.copytree(source, target, dirs_exist_ok=True)
    except OSError:
        pass
