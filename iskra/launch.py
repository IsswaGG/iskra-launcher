"""Сборка командной строки и запуск клиента игры."""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import APP_NAME, APP_VERSION
from .meta import ResolvedVersion, allowed_by_rules, features
from .util import Cancelled, CancelToken, ensure_dir

CREATE_NO_WINDOW = 0x08000000 if sys.platform.startswith("win") else 0


class LaunchError(Exception):
    pass


def _collect_args(entries, feats: dict) -> list[str]:
    out: list[str] = []
    for entry in entries or []:
        if isinstance(entry, str):
            out.append(entry)
        elif isinstance(entry, dict):
            if allowed_by_rules(entry.get("rules"), feats):
                value = entry.get("value")
                if isinstance(value, list):
                    out.extend(str(item) for item in value)
                elif value is not None:
                    out.append(str(value))
    return out


def _substitute(text: str, variables: dict) -> str:
    for key, value in variables.items():
        token = "${" + key + "}"
        if token in text:
            text = text.replace(token, str(value))
    return text


def split_extra(value) -> list[str]:
    if not value:
        return []
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value]
    try:
        return shlex.split(str(value), posix=False)
    except ValueError:
        return str(value).split()


def build_command(resolved: ResolvedVersion, *, game_dir, account: dict, java_path: str,
                  paths, ram_min: int = 1024, ram_max: int = 4096, width: int = 1280,
                  height: int = 720, custom_resolution: bool = False, jvm_extra="",
                  game_extra="") -> list[str]:
    game_dir = Path(game_dir)
    ensure_dir(game_dir)
    natives = paths.natives_dir(resolved.id)
    ensure_dir(natives)
    base_id = getattr(resolved, "base_id", resolved.id)
    client_jar = paths.client_jar(base_id)
    if not client_jar.is_file():
        client_jar = paths.client_jar(resolved.id)

    classpath_parts = [str(paths.library_file(lib.path)) for lib in resolved.libraries]
    classpath_parts.append(str(client_jar))
    classpath = os.pathsep.join(classpath_parts)

    custom = bool(custom_resolution and width and height)
    feats = features(custom)

    variables = {
        "auth_player_name": account.get("name", "Player"),
        "auth_uuid": str(account.get("uuid", "")).replace("-", ""),
        "auth_access_token": "0",
        "auth_session": "0",
        "user_type": "legacy",
        "user_properties": "{}",
        "auth_xuid": "",
        "clientid": "",
        "version_name": resolved.id,
        "version_type": resolved.type or "release",
        "game_directory": str(game_dir),
        "assets_root": str(paths.assets_dir()),
        "assets_index_name": resolved.assets_id,
        "natives_directory": str(natives),
        "launcher_name": APP_NAME,
        "launcher_version": APP_VERSION,
        "classpath": classpath,
        "classpath_separator": os.pathsep,
        "library_directory": str(paths.libraries_dir()),
        "resolution_width": str(int(width or 1280)),
        "resolution_height": str(int(height or 720)),
        "quickPlayPath": "",
        "quickPlaySingleplayer": "",
        "quickPlayMultiplayer": "",
        "quickPlayRealms": "",
    }

    jvm_args = _collect_args((resolved.arguments or {}).get("jvm"), feats)
    if not jvm_args:
        jvm_args = ["-Djava.library.path=${natives_directory}", "-cp", "${classpath}"]

    if resolved.minecraft_arguments:
        try:
            game_args = shlex.split(resolved.minecraft_arguments, posix=False)
        except ValueError:
            game_args = resolved.minecraft_arguments.split()
    else:
        game_args = _collect_args((resolved.arguments or {}).get("game"), feats)

    def has_flag(flag: str) -> bool:
        return any(arg == flag for arg in game_args)

    defaults = [
        ("--username", "${auth_player_name}"),
        ("--version", "${version_name}"),
        ("--gameDir", "${game_directory}"),
        ("--assetsDir", "${assets_root}"),
        ("--assetIndex", "${assets_index_name}"),
        ("--uuid", "${auth_uuid}"),
        ("--accessToken", "${auth_access_token}"),
        ("--userType", "${user_type}"),
        ("--versionType", "${version_type}"),
    ]
    for flag, token in defaults:
        if not has_flag(flag):
            game_args.extend([flag, token])
    if custom:
        if not has_flag("--width"):
            game_args.extend(["--width", "${resolution_width}"])
        if not has_flag("--height"):
            game_args.extend(["--height", "${resolution_height}"])

    command: list[str] = [
        str(java_path),
        f"-Xms{int(ram_min)}m",
        f"-Xmx{int(ram_max)}m",
        f"-Dminecraft.launcher.brand=Iskra",
        f"-Dminecraft.launcher.version={APP_VERSION}",
    ]
    log_argument = str(((resolved.logging or {}).get("client") or {}).get("argument") or "")
    if log_argument:
        config_file = paths.version_log_config(resolved.id)
        if config_file.is_file():
            command.append(_substitute(log_argument, {"path": str(config_file)}))
    command.extend(split_extra(jvm_extra))
    command.extend(_substitute(arg, variables) for arg in jvm_args)
    command.append(resolved.main_class)
    command.extend(_substitute(arg, variables) for arg in game_args)
    command.extend(split_extra(game_extra))
    return command


class LogFormatter:
    """Превращает XML-вывод log4j в читаемые строки для интерфейса."""

    def __init__(self) -> None:
        self._level = "INFO"
        self._buf: list[str] = []
        self._collecting = False

    def feed(self, line: str) -> str | None:
        stripped = line.strip()
        if stripped.startswith("<log4j:Event"):
            match = re.search(r'level="([A-Z]+)"', stripped)
            if match:
                self._level = match.group(1)
            self._collecting = False
            self._buf = []
            return None
        if stripped.startswith("</log4j:Event"):
            return None
        if self._collecting or "<![CDATA[" in line:
            chunk = line.split("<![CDATA[", 1)[1] if "<![CDATA[" in line else line
            self._collecting = True
            if "]]>" in chunk:
                self._buf.append(chunk.split("]]>", 1)[0])
                text = "\\n".join(self._buf)
                self._buf = []
                self._collecting = False
                if not text.strip():
                    return None
                text = text.replace('\\n', '\n').replace('\\t', '    ')
                return f"[{self._level}] {text}"
            self._buf.append(chunk)
            return None
        if stripped.startswith("<log4j:") or stripped.startswith("</log4j"):
            return None
        return line


class GameSession:
    """Запущенный клиент: читает вывод, пишет лог, умеет останавливаться."""

    def __init__(self, command: list[str], cwd, log_file, on_line=None) -> None:
        self.command = command
        self.cwd = Path(cwd)
        self.log_file = Path(log_file)
        self.on_line = on_line
        self.process: subprocess.Popen | None = None
        self.exit_code: int | None = None
        self.started_at = 0.0
        self._reader: threading.Thread | None = None
        self._log_handle = None
        self._formatter = LogFormatter()

    @property
    def running(self) -> bool:
        return self.process is not None and self.process.poll() is None

    def start(self) -> None:
        ensure_dir(self.cwd)
        ensure_dir(self.log_file.parent)
        self._log_handle = open(self.log_file, "w", encoding="utf-8", errors="replace")
        self._log_handle.write(" ".join(self.command) + "\n\n")
        self._log_handle.flush()
        try:
            self.process = subprocess.Popen(
                self.command, cwd=str(self.cwd),
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL, bufsize=1, text=True,
                encoding="utf-8", errors="replace",
                creationflags=CREATE_NO_WINDOW,
            )
        except OSError as exc:
            raise LaunchError(f"Не удалось запустить Java: {exc}") from exc
        self.started_at = time.time()
        self._reader = threading.Thread(target=self._pump, name="game-log", daemon=True)
        self._reader.start()

    def _pump(self) -> None:
        assert self.process is not None
        assert self.process.stdout is not None
        for line in self.process.stdout:
            text = line.rstrip("\r\n")
            if self._log_handle:
                self._log_handle.write(text + "\n")
                self._log_handle.flush()
            if self.on_line:
                try:
                    display = self._formatter.feed(text)
                    if display is not None:
                        self.on_line(display)
                except Exception:  # noqa: BLE001
                    pass
        self.exit_code = self.process.wait()
        if self._log_handle:
            self._log_handle.write(f"\n[процесс завершён, код {self.exit_code}]\n")
            self._log_handle.flush()
            self._log_handle.close()
            self._log_handle = None

    def stop(self, timeout: float = 12.0) -> None:
        proc = self.process
        if proc is None or proc.poll() is not None:
            return
        try:
            proc.terminate()
        except OSError:
            return
        deadline = time.time() + timeout
        while time.time() < deadline and proc.poll() is None:
            time.sleep(0.2)
        if proc.poll() is None:
            if sys.platform.startswith("win"):
                try:
                    subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                                   capture_output=True, creationflags=CREATE_NO_WINDOW)
                except OSError:
                    pass
            else:
                # Linux/macOS: сначала SIGTERM (уже отправлен выше), затем SIGKILL
                try:
                    proc.kill()
                except OSError:
                    pass
