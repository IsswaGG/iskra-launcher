"""Один экземпляр лаунчера: именованный мьютекс в Windows, flock в Linux/macOS."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

_MUTEX_NAME = "IskraLauncherSingleInstance"
_LOCK_NAME = "iskra-launcher.lock"

_HANDLE = None      # Windows: HANDLE мьютекса
_LOCKFILE = None    # POSIX: открытый файл с flock


# ---------------------------------------------------------------- Windows ---
def _acquire_windows() -> bool:
    global _HANDLE
    import ctypes

    # use_last_error обязателен: иначе GetLastError возвращает чужой код
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_wchar_p]
    handle = kernel32.CreateMutexW(None, False, _MUTEX_NAME)
    error = ctypes.get_last_error()
    if not handle:
        return True
    _HANDLE = handle
    return error != 183  # ERROR_ALREADY_EXISTS


def _release_windows() -> None:
    global _HANDLE
    if _HANDLE is None:
        return
    try:
        import ctypes

        ctypes.windll.kernel32.CloseHandle(_HANDLE)
    except Exception:  # noqa: BLE001
        pass
    _HANDLE = None


# ------------------------------------------------------------------ POSIX ---
def _lock_path() -> Path:
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    base = Path(runtime) if runtime and Path(runtime).is_dir() else Path(tempfile.gettempdir())
    user = os.environ.get("USER") or os.environ.get("LOGNAME") or str(os.getuid())
    return base / f"{_LOCK_NAME}-{user}"


def _acquire_posix() -> bool:
    """flock: второй процесс сразу получает False, блокировка снимается при выходе."""
    global _LOCKFILE
    try:
        import fcntl
    except ImportError:  # экзотическая платформа — не мешаем запуску
        return True
    path = _lock_path()
    try:
        handle = open(path, "a+", encoding="utf-8")
    except OSError:
        return True
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return False
    try:
        handle.seek(0)
        handle.truncate()
        handle.write(str(os.getpid()))
        handle.flush()
    except OSError:
        pass
    _LOCKFILE = handle
    return True


def _release_posix() -> None:
    global _LOCKFILE
    if _LOCKFILE is None:
        return
    try:
        import fcntl

        fcntl.flock(_LOCKFILE.fileno(), fcntl.LOCK_UN)
    except Exception:  # noqa: BLE001
        pass
    try:
        _LOCKFILE.close()
    except OSError:
        pass
    _LOCKFILE = None


# ------------------------------------------------------------------ общее ---
def acquire() -> bool:
    """True, если это первый запуск лаунчера."""
    if sys.platform.startswith("win"):
        return _acquire_windows()
    return _acquire_posix()


def release() -> None:
    if sys.platform.startswith("win"):
        _release_windows()
    else:
        _release_posix()


def focus_existing() -> bool:
    """Поднимает окно уже запущенного лаунчера (если получится)."""
    if not sys.platform.startswith("win"):
        return False
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        found: list[int] = []

        def visit(hwnd, _param):
            length = user32.GetWindowTextLengthW(hwnd)
            if not length:
                return True
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            if buffer.value.startswith("Искра"):
                found.append(hwnd)
                return False
            return True

        callback = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(visit)
        user32.EnumWindows(callback, 0)
        if not found:
            return False
        hwnd = found[0]
        user32.ShowWindow(hwnd, 9)          # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
        return True
    except Exception:  # noqa: BLE001
        return False


# ------------------------------------------------- активация существующего окна ---
import socket  # noqa: E402
import threading  # noqa: E402

_PORT = 51937
_SERVER = None


def start_server(callback) -> bool:
    """Слушает localhost: новый запуск просит показать окно."""
    global _SERVER
    try:
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind(("127.0.0.1", _PORT))
        server.listen(4)
        server.settimeout(0.5)
    except OSError:
        return False
    _SERVER = server

    def loop() -> None:
        while _SERVER is server:
            try:
                conn, _addr = server.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                conn.settimeout(2.0)
                try:
                    data = conn.recv(64)
                except OSError:
                    data = b""
                if data.strip() in (b"show", b"activate"):
                    state = "visible"
                    try:
                        state = callback() or "visible"
                    except Exception:  # noqa: BLE001
                        pass
                    try:
                        conn.sendall(str(state).encode("utf-8"))
                    except OSError:
                        pass
            finally:
                try:
                    conn.close()
                except OSError:
                    pass

    threading.Thread(target=loop, daemon=True, name="iskra-activate").start()
    return True


def stop_server() -> None:
    global _SERVER
    if _SERVER is not None:
        try:
            _SERVER.close()
        except OSError:
            pass
        _SERVER = None


def notify_existing(timeout: float = 1.5) -> str | None:
    """Просит показать окно. Возвращает hidden/visible или None, если никто не ответил."""
    if sys.platform.startswith("win"):
        try:
            import ctypes

            ctypes.windll.user32.AllowSetForegroundWindow(-1)
        except Exception:  # noqa: BLE001
            pass
    try:
        with socket.create_connection(("127.0.0.1", _PORT), timeout=timeout) as conn:
            conn.sendall(b"show")
            conn.settimeout(timeout)
            answer = conn.recv(32).decode("utf-8", "ignore").strip()
        return answer or "visible"
    except OSError:
        return None
