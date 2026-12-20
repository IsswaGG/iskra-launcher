"""Слой приложения: связывает настройки, сеть, установку, сборки и запуск."""

from __future__ import annotations

import shutil
import time
from pathlib import Path

from .accounts import Accounts
from .config import Settings
from .install import Installer, ensure_legacy_resources
from .instances import (Instance, InstanceError, InstanceManager, export_mrpack,
                        extract_mrpack_overrides, loader_from_dependencies, mrpack_files,
                        prepare_session_dir, read_mrpack_index)
from .java import JavaManager, probe_exe
from .launch import GameSession, LaunchError, build_command
from .loaders import (LoaderError, fabric_loaders, forge_versions, install_fabric,
                      install_forge, install_neoforge, install_quilt, neoforge_versions,
                      quilt_loaders)
from .meta import VersionError, VersionMeta
from .net import Net, NetworkError
from .util import Cancelled, CancelToken, Progress, ensure_dir, is_ascii_path, remove_tree


class ServiceError(Exception):
    pass


class LauncherService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings().load()
        self.migrated_to = self.settings.migrate_data_dir()
        self.paths = self.settings.paths.ensure()
        self.net = Net()
        self.meta = VersionMeta(self.net, self.paths)
        self.java = JavaManager(self.net, self.paths, self.settings)
        self.accounts = Accounts(self.settings)
        self.instances = InstanceManager(self.paths)
        self.session: GameSession | None = None

    # --- версии и загрузчики ---------------------------------------------
    def break_files_for_test(self, vid: str) -> list[str]:
        """Ломает пару файлов ресурсов, чтобы посмотреть проверку и починку.

        Один объект удаляется, второй обрезается — в отчёте будут и «нет файла»,
        и «неверный размер». Всё восстанавливается кнопкой «Починить».
        """
        from .util import read_json

        resolved = self.meta.resolve(vid)
        index_id = str((resolved.asset_index or {}).get("id") or resolved.assets_id)
        index = read_json(self.paths.asset_index_file(index_id), {}) or {}
        objects = (index.get("objects") or {}).items()
        picked = sorted(objects, key=lambda kv: int((kv[1] or {}).get("size") or 0))[:2]
        broken: list[str] = []
        for position, (name, info) in enumerate(picked):
            sha1 = (info or {}).get("hash")
            if not sha1:
                continue
            path = self.paths.asset_object(sha1)
            if not path.is_file():
                continue
            try:
                if position == 0:
                    path.unlink()
                else:
                    path.write_bytes(b"0")
            except OSError:
                continue
            broken.append(str(name))
        return broken

    def verify_version(self, vid: str, quick: bool = True, progress=None, token=None):
        """Сверяет файлы версии с манифестом, ничего не скачивая."""
        from .verify import verify_version as _verify

        return _verify(self.meta, self.paths, vid, quick=quick, progress=progress, token=token)

    def repair_version(self, vid: str, progress=None, token=None):
        """Перекачивает только битые файлы и возвращает свежий отчёт."""
        from .verify import verify_version as _verify

        progress = progress or Progress()
        self.install_version(vid, progress, token, force=True)
        return _verify(self.meta, self.paths, vid, quick=True, progress=progress, token=token)

    def install_version(self, vid: str, progress: Progress | None = None,
                        token: CancelToken | None = None, force: bool = False):
        progress = progress or Progress()
        token = token or CancelToken()
        return Installer(self.meta, self.paths, self.net).install(vid, progress, token, force=force)

    SETTINGS_FILES = ("instance.json", "options.txt", "optionsof.txt", "servers.dat",
                      "servers.essential.dat", "usercache.json", "usernamecache.json")

    def settings_dir(self, instance) -> Path:
        return self.paths.data / "backups" / "settings" / instance.id

    def backup_settings(self, instance, keep: int = 5) -> Path | None:
        """Снимок настроек сборки (options.txt, servers.dat, сам instance.json)."""
        source = Path(instance.root)
        target = self.settings_dir(instance) / time.strftime("%Y%m%d-%H%M%S")
        copied = 0
        try:
            target.mkdir(parents=True, exist_ok=True)
            for name in self.SETTINGS_FILES:
                src = source / name
                if src.is_file():
                    shutil.copy2(src, target / name)
                    copied += 1
        except OSError:
            return None
        if not copied:
            try:
                target.rmdir()
            except OSError:
                pass
            return None
        snapshots = self.settings_snapshots(instance)
        for old in snapshots[keep:]:
            shutil.rmtree(old, ignore_errors=True)
        return target

    def settings_snapshots(self, instance) -> list[Path]:
        folder = self.settings_dir(instance)
        if not folder.is_dir():
            return []
        items = [item for item in folder.iterdir() if item.is_dir()]
        return sorted(items, key=lambda item: item.name, reverse=True)

    def restore_settings(self, instance, snapshot=None) -> int:
        """Возвращает настройки из последнего (или указанного) снимка."""
        snapshots = self.settings_snapshots(instance)
        if not snapshots:
            return 0
        source = Path(snapshot) if snapshot else snapshots[0]
        target = Path(instance.root)
        count = 0
        try:
            for item in source.iterdir():
                if item.is_file():
                    shutil.copy2(item, target / item.name)
                    count += 1
        except OSError:
            return count
        return count

    def tidy_instances(self) -> None:
        """Приводит старые автосборки к коротким именам и убирает мусорные."""
        from .naming import clean_name, short_version, version_badge

        for item in self.instances.list():
            if item.loader == "vanilla" and item.version_id.startswith(
                    ("fabric-loader-", "quilt-loader-", "forge-", "neoforge-")):
                # сборка-пустышка из старой ошибки выбора версии
                try:
                    self.instances.delete(item.id)
                except Exception:  # noqa: BLE001
                    pass
                continue
            if item.loader == "vanilla":
                import re as _re

                want = clean_name(version_badge(item.version_id))
                auto = (item.name.startswith("Minecraft ")
                        or item.name == short_version(item.version_id)
                        or _re.search(r"S-\d+", item.name) is not None
                        or "snapshot" in item.name)
                if item.name != want and auto:
                    try:
                        item.name = want
                        item.save()
                    except Exception:  # noqa: BLE001
                        pass

    def visible_instances(self) -> list[Instance]:
        """Сборки для интерфейса: служебные (созданные под версию) не показываем."""
        return [item for item in self.instances.list() if not item.data.get("hidden")]

    def instance_for_version(self, vid: str) -> Instance:
        """Ванильная сборка ровно этой версии: находит существующую или создаёт.

        Сборки с модами (Forge/Fabric) не подходят, даже если версия игры та же:
        иначе выбор «1.12.2» открывал бы модовую сборку вместо чистого Minecraft.
        """
        for item in self.instances.list():
            if item.loader == "vanilla" and item.version_id == vid:
                return item
        from .naming import clean_name, version_badge

        instance = self.create_instance(clean_name(version_badge(vid)), vid, "vanilla", "")
        # служебная сборка: нужна только чтобы играть версию, в списке сборок её нет
        instance.data["hidden"] = True
        instance.save()
        return instance

    def install_loader(self, kind: str, game: str, loader_version: str = "",
                       progress: Progress | None = None,
                       token: CancelToken | None = None) -> str:
        progress = progress or Progress()
        token = token or CancelToken()
        kind = (kind or "vanilla").lower()
        if kind == "vanilla":
            self.install_version(game, progress, token)
            return game
        if kind == "fabric":
            if not loader_version:
                items = fabric_loaders(self.net, game, limit=1)
                if not items:
                    raise ServiceError("Fabric не поддерживает эту версию")
                loader_version = items[0]["version"]
            return install_fabric(self.meta, self.net, self.paths, game, loader_version, progress, token)
        if kind == "quilt":
            if not loader_version:
                items = quilt_loaders(self.net, game, limit=1)
                if not items:
                    raise ServiceError("Quilt не поддерживает эту версию")
                loader_version = items[0]["version"]
            return install_quilt(self.meta, self.net, self.paths, game, loader_version, progress, token)
        if kind in ("forge", "neoforge"):
            if not loader_version:
                values = forge_versions(self.net, game) if kind == "forge" else neoforge_versions(self.net, game)
                if not values:
                    raise ServiceError(f"{kind} не найден для версии {game}")
                loader_version = values[0]
            resolved = self.meta.resolve(game)
            java_info = self.pick_java(resolved.java_major, progress, token)
            if kind == "forge":
                return install_forge(self.meta, self.net, self.paths, game, loader_version,
                                     java_info["path"], progress, token)
            return install_neoforge(self.meta, self.net, self.paths, game, loader_version,
                                    java_info["path"], progress, token)
        raise ServiceError(f"Неизвестный загрузчик: {kind}")

    def delete_version(self, vid: str) -> None:
        remove_tree(self.paths.version_dir(vid))

    def installed_versions(self) -> list[str]:
        return [vid for vid in self.meta.local_versions() if self.meta.is_installed(vid)]

    # --- сборки ------------------------------------------------------------
    def normalize_instance_paths(self) -> int:
        return self.instances.normalize_ids()

    def create_instance(self, name: str, mc_version: str, loader: str = "vanilla",
                        loader_version: str = "", progress: Progress | None = None,
                        token: CancelToken | None = None) -> Instance:
        from .naming import clean_name

        progress = progress or Progress()
        token = token or CancelToken()
        instance = self.instances.create(clean_name(name), mc_version, loader, loader_version, mc_version)
        if loader in ("fabric", "quilt") and not is_ascii_path(instance.game_dir):
            self.instances.normalize_ids()
            instance = self.instances.get(instance.id) or instance
        if loader in ("fabric", "quilt") and not is_ascii_path(instance.game_dir):
            self.instances.delete(instance.id)
            raise ServiceError(
                "Не удалось подготовить путь для Fabric: в папке сборки осталась кириллица."
            )
        try:
            version_id = self.install_loader(loader, mc_version, loader_version, progress, token)
        except Exception:
            self.instances.delete(instance.id)
            raise
        instance.data["version_id"] = version_id
        instance.save()
        self.settings.data["last_instance"] = instance.id
        self.settings.save()
        return instance

    def import_mrpack(self, archive, progress: Progress | None = None,
                      token: CancelToken | None = None) -> Instance:
        progress = progress or Progress()
        token = token or CancelToken()
        index = read_mrpack_index(Path(archive))
        deps = index.get("dependencies") or {}
        game = str(deps.get("minecraft") or "")
        if not game:
            raise ServiceError("В модпаке не указана версия Minecraft")
        loader, loader_version = loader_from_dependencies(deps)
        instance = self.instances.create(str(index.get("name") or Path(archive).stem), game,
                                         loader, loader_version, game)
        try:
            version_id = self.install_loader(loader, game, loader_version, progress, token)
            instance.data["version_id"] = version_id
            instance.save()
            progress.set_stage("Модпак: извлечение файлов", instance.name)
            extract_mrpack_overrides(Path(archive), instance.root)
            items = mrpack_files(index)
            total = len(items)
            for number, item in enumerate(items, 1):
                token.raise_if_cancelled()
                progress.set_stage("Модпак: файлы", f"{number}/{total}")
                dest = instance.root / item["path"]
                ensure_dir(dest.parent)
                self.net.download(item["url"], dest, sha1=item["sha1"] or None, token=token)
        except Exception:
            self.instances.delete(instance.id)
            raise
        return instance

    def export_instance(self, instance: Instance, destination) -> Path:
        return export_mrpack(instance, Path(destination))

    # --- Java ----------------------------------------------------------------
    def pick_java(self, major: int, progress: Progress | None = None,
                  token: CancelToken | None = None) -> dict:
        progress = progress or Progress()
        configured = str(self.settings.java.get("path") or "").strip()
        if configured:
            exe = Path(configured)
            if exe.is_dir():
                exe = exe / "bin" / "java.exe"
            info = probe_exe(exe)
            if info:
                info["source"] = "указан вручную"
                return info
        info = self.java.best(major)
        if info and info["major"] >= major:
            return info
        if not self.settings.java.get("auto", True):
            raise ServiceError(f"Нужна Java {major} или новее — укажи путь в настройках")
        progress.set_stage("Java: подготовка рантайма", f"Java {major}")
        return self.java.ensure("", major, progress, token)

    # --- запуск ---------------------------------------------------------------
    def game_dir_for(self, instance: Instance, account: dict) -> Path:
        """Первый (основной) аккаунт играет в папке сборки, остальные — в своих сессиях."""
        owner = str(instance.data.get("owner_uuid") or "")
        if not owner:
            instance.data["owner_uuid"] = account["uuid"]
            instance.save()
            owner = account["uuid"]
        if account["uuid"] == owner:
            return instance.game_dir
        return prepare_session_dir(instance, account)

    def account_for(self, instance: Instance) -> dict | None:
        wanted = str(instance.data.get("account_uuid") or "")
        if wanted:
            account = self.accounts.get(wanted)
            if account is not None:
                return account
            # аккаунт удалён — забываем привязку, чтобы не путать игрока
            instance.data.pop("account_uuid", None)
            try:
                instance.save()
            except Exception:  # noqa: BLE001
                pass
        return self.accounts.current()

    def account_by_name(self, name: str) -> dict | None:
        for item in self.accounts.all():
            if item["name"] == name:
                return item
        return None

    def launch(self, instance: Instance, on_line=None, progress: Progress | None = None,
               token: CancelToken | None = None, account: dict | None = None) -> GameSession:
        progress = progress or Progress()
        token = token or CancelToken()
        account = account or self.account_for(instance)
        if account is None:
            raise ServiceError("Сначала добавь локальный аккаунт: Настройки → Аккаунт")
        why = self.check_launchable(instance)
        if why:
            raise ServiceError(why)
        resolved = self.meta.resolve(instance.version_id)
        setattr(resolved, "base_id", self.meta.chain(instance.version_id)[-1].get("id"))
        java_info = self.pick_java(resolved.java_major, progress, token)
        ram_min, ram_max = self.settings.ram()
        override = int(instance.data.get("ram_max_mb") or 0)
        if override > 0:
            ram_max = override
            ram_min = min(ram_min, ram_max)
        launch_cfg = self.settings.launch
        extra_jvm = " ".join(filter(None, [str(launch_cfg.get("jvm_args") or ""),
                                           str(instance.data.get("jvm_args") or "")]))
        game_dir = self.game_dir_for(instance, account)
        command = build_command(
            resolved,
            game_dir=game_dir,
            account=account,
            java_path=java_info["launch"],
            paths=self.paths,
            ram_min=ram_min,
            ram_max=ram_max,
            width=int(launch_cfg.get("width") or 1280),
            height=int(launch_cfg.get("height") or 720),
            custom_resolution=bool(launch_cfg.get("custom_resolution")),
            jvm_extra=extra_jvm,
            game_extra=str(launch_cfg.get("game_args") or ""),
        )
        self._fix_dpi(java_info)
        try:
            self.backup_settings(instance)
        except Exception:  # noqa: BLE001
            pass
        ensure_legacy_resources(resolved, game_dir, self.paths)
        self._apply_fullscreen(instance, game_dir)
        log_file = (self.paths.logs_dir()
                    / f"{instance.id}-{account['name']}-{time.strftime('%Y%m%d-%H%M%S')}.log")
        session = GameSession(command, game_dir, log_file, on_line=on_line)
        session.start()
        instance.touch()
        self.session = session
        return session

    def _fix_dpi(self, java_info: dict) -> None:
        """Java 8 при масштабировании Windows даёт окно больше экрана — лечим флагом."""
        try:
            from . import dpi

            dpi.java8_fix(java_info)
        except Exception:  # noqa: BLE001
            pass

    def check_launchable(self, instance: Instance) -> str | None:
        if not self.meta.is_installed(instance.version_id):
            return f"Версия {instance.version_id} не установлена — установи её на вкладке «Версии»"
        if instance.loader in ("fabric", "quilt") and not is_ascii_path(instance.game_dir):
            self.instances.normalize_ids()
            instance = self.instances.get(instance.id) or instance
        if instance.loader in ("fabric", "quilt") and not is_ascii_path(instance.game_dir):
            return ("Fabric и Quilt не умеют работать с кириллицей в пути к папке игры.\n"
                    "Перенеси папку данных на путь без русских букв: Настройки → Папки → Сменить")
        return None

    def _apply_fullscreen(self, instance: Instance, game_dir: Path | None = None) -> None:
        wanted = bool(self.settings.launch.get("fullscreen"))
        path = Path(game_dir or instance.game_dir) / "options.txt"
        lines: list[str] = []
        if path.is_file():
            try:
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                lines = []
        value = f"fullscreen:{'true' if wanted else 'false'}"
        replaced = False
        out = []
        for line in lines:
            if line.startswith("fullscreen:"):
                out.append(value)
                replaced = True
            else:
                out.append(line)
        if not replaced:
            out.append(value)
        try:
            ensure_dir(path.parent)
            path.write_text("\n".join(out) + "\n", encoding="utf-8")
        except OSError:
            pass


    def backup_instance(self, instance: Instance) -> Path:
        """Складывает миры, моды и конфиги сборки в zip."""
        import zipfile as _zipfile

        out_dir = ensure_dir(self.paths.data / "backups")
        stamp = time.strftime("%Y%m%d-%H%M%S")
        target = out_dir / f"{instance.id}-{stamp}.zip"
        parts = ("saves", "mods", "config", "options.txt", "servers.dat", "instance.json")
        with _zipfile.ZipFile(target, "w", _zipfile.ZIP_DEFLATED) as archive:
            for part in parts:
                path = instance.root / part
                if path.is_file():
                    archive.write(path, part)
                elif path.is_dir():
                    for item in path.rglob("*"):
                        if item.is_file():
                            archive.write(item, item.relative_to(instance.root).as_posix())
        return target

    # --- прочее ---------------------------------------------------------------
    def stop_game(self) -> None:
        if self.session is not None:
            self.session.stop()

    def total_size(self) -> int:
        from .util import dir_size
        return dir_size(self.paths.data)
