"""Работа с окнами игры: подпись ника в заголовке и вывод окна на передний план."""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

_IS_WINDOWS = sys.platform.startswith("win")

if _IS_WINDOWS:
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _ENUM_PROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
else:  # pragma: no cover - лаунчер работает на Windows
    _user32 = None
    _ENUM_PROC = None


def _windows_for_pid(pid: int) -> list[int]:
    if not _IS_WINDOWS or not pid:
        return []
    handles: list[int] = []

    def callback(hwnd, _lparam):
        process_id = wintypes.DWORD()
        _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(process_id))
        if process_id.value == pid and _user32.IsWindowVisible(hwnd):
            if _user32.GetWindowTextLengthW(hwnd):
                handles.append(int(hwnd))
        return True

    _user32.EnumWindows(_ENUM_PROC(callback), 0)
    return handles


def window_title(hwnd: int) -> str:
    if not _IS_WINDOWS:
        return ""
    length = _user32.GetWindowTextLengthW(hwnd)
    if length <= 0:
        return ""
    buffer = ctypes.create_unicode_buffer(length + 1)
    _user32.GetWindowTextW(hwnd, buffer, length + 1)
    return buffer.value


def retitle_process(pid: int, suffix: str) -> str | None:
    """Дописывает ник к заголовку окна игры, если его там ещё нет."""
    if not _IS_WINDOWS or not suffix:
        return None
    for hwnd in _windows_for_pid(pid):
        title = window_title(hwnd)
        if not title or suffix in title:
            continue
        try:
            _user32.SetWindowTextW(hwnd, f"{title} — {suffix}")
        except OSError:
            continue
        return f"{title} — {suffix}"
    return None


def focus_process(pid: int) -> bool:
    """Поднимает окно игры на передний план."""
    if not _IS_WINDOWS:
        return False
    for hwnd in _windows_for_pid(pid):
        try:
            if _user32.IsIconic(hwnd):
                _user32.ShowWindow(hwnd, 9)  # SW_RESTORE
            _user32.SetForegroundWindow(hwnd)
            return True
        except OSError:
            continue
    return False


def minimize_process(pid: int) -> bool:
    """Сворачивает окна процесса: нужно, чтобы показать лаунчер поверх игры."""
    if not _IS_WINDOWS or not pid:
        return False
    done = False
    for hwnd in _windows_for_pid(pid):
        try:
            _user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
            done = True
        except OSError:
            continue
    return done


def bring_to_front(hwnd: int) -> bool:
    """Поднимает окно лаунчера на передний план."""
    if not _IS_WINDOWS or not hwnd:
        return False
    try:
        if _user32.IsIconic(hwnd):
            _user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        else:
            _user32.ShowWindow(hwnd, 5)  # SW_SHOW
        _user32.SetForegroundWindow(hwnd)
        return True
    except OSError:
        return False
