"""Иконка в системном трее Windows (без сторонних библиотек).

Иконка живёт в отдельном потоке со своим скрытым окном и циклом сообщений —
клики обрабатываются надёжно и не мешают Tk, даже когда запущена игра.
"""

from __future__ import annotations

import ctypes
import sys
import threading
from ctypes import wintypes
from pathlib import Path

WM_APP = 0x8000
WM_TRAY = WM_APP + 1
WM_STOP = WM_APP + 2

WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_DESTROY = 0x0002

NIM_ADD = 0
NIM_MODIFY = 1
NIM_DELETE = 2
NIF_MESSAGE = 0x01
NIF_ICON = 0x02
NIF_TIP = 0x04

IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
LR_DEFAULTSIZE = 0x0040

TPM_RETURNCMD = 0x0100
TPM_RIGHTBUTTON = 0x0002
MF_STRING = 0x0000
MF_SEPARATOR = 0x0800
MF_GRAYED = 0x0001

CS_HREDRAW = 0x0002
CS_VREDRAW = 0x0001
WS_POPUP = 0x80000000

WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT,
                             wintypes.WPARAM, wintypes.LPARAM)


def _log(message: str) -> None:
    import os
    import time as _time

    try:
        base = os.environ.get("LOCALAPPDATA") or os.environ.get("TEMP") or "."
        path = Path(base) / "Iskra" / "tray.log"
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(f"{_time.strftime('%H:%M:%S')} {message}\n")
    except OSError:
        pass


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("hWnd", wintypes.HWND),
        ("uID", wintypes.UINT),
        ("uFlags", wintypes.UINT),
        ("uCallbackMessage", wintypes.UINT),
        ("hIcon", wintypes.HICON),
        ("szTip", wintypes.WCHAR * 128),
        ("dwState", wintypes.DWORD),
        ("dwStateMask", wintypes.DWORD),
        ("szInfo", wintypes.WCHAR * 256),
        ("uVersion", wintypes.UINT),
        ("szInfoTitle", wintypes.WCHAR * 64),
        ("dwInfoFlags", wintypes.DWORD),
        ("guidItem", ctypes.c_byte * 16),
        ("hBalloonIcon", wintypes.HICON),
    ]


class WNDCLASSW(ctypes.Structure):
    _fields_ = [
        ("style", wintypes.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wintypes.HINSTANCE),
        ("hIcon", wintypes.HICON),
        ("hCursor", wintypes.HANDLE),
        ("hbrBackground", wintypes.HBRUSH),
        ("lpszMenuName", wintypes.LPCWSTR),
        ("lpszClassName", wintypes.LPCWSTR),
    ]


class TrayIcon:
    """Иконка трея с меню; все колбэки вызываются из своего потока."""

    _class_name = "IskraTrayWindow"
    _class_registered = False
    _class_lock = threading.Lock()

    def __init__(self, window, icon_path, title: str,
                 on_open, on_exit, menu_items=None) -> None:
        self._window = window
        self._title = title
        self._on_open = on_open
        self._on_exit = on_exit
        self._menu_items = menu_items or []
        self._hwnd = None
        self._icon = None
        self._data = None
        self._ready = threading.Event()
        self._thread = None
        self._alive = False
        self._icon_path = str(icon_path or "")
        self._user32 = None
        self._shell32 = None
        if sys.platform.startswith("win"):
            user32 = ctypes.windll.user32
            user32.DefWindowProcW.restype = ctypes.c_ssize_t
            user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT,
                                              wintypes.WPARAM, wintypes.LPARAM]
            user32.CreatePopupMenu.restype = wintypes.HMENU
            user32.TrackPopupMenu.restype = ctypes.c_int
            self._thread = threading.Thread(target=self._run, daemon=True,
                                            name="iskra-tray")
            self._thread.start()
            self._ready.wait(2.0)

    # --- поток с окном ------------------------------------------------------
    def _run(self) -> None:
        try:
            shell32 = ctypes.windll.shell32
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            self._shell32 = shell32
            self._user32 = user32
            self._kernel32 = kernel32

            shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD,
                                                  ctypes.POINTER(NOTIFYICONDATAW)]
            user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
            user32.CreateWindowExW.argtypes = [
                wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
            user32.CreateWindowExW.restype = wintypes.HWND
            kernel32.GetModuleHandleW.restype = wintypes.HINSTANCE

            self._taskbar_created = user32.RegisterWindowMessageW("TaskbarCreated")
            self._proc = WNDPROC(self._wndproc)
            with TrayIcon._class_lock:
                if not TrayIcon._class_registered:
                    wc = WNDCLASSW()
                    wc.style = CS_HREDRAW | CS_VREDRAW
                    wc.lpfnWndProc = self._proc
                    wc.hInstance = kernel32.GetModuleHandleW(None)
                    wc.lpszClassName = self._class_name
                    user32.RegisterClassW(ctypes.byref(wc))
                    TrayIcon._class_registered = True

            self._hwnd = user32.CreateWindowExW(
                0, self._class_name, "Iskra tray", WS_POPUP,
                0, 0, 0, 0, None, None, kernel32.GetModuleHandleW(None), None)
            if not self._hwnd:
                _log("окно трея не создано")
                self._ready.set()
                return

            icon = None
            path = Path(self._icon_path)
            if path.is_file():
                icon = user32.LoadImageW(None, str(path), IMAGE_ICON, 0, 0,
                                         LR_LOADFROMFILE | LR_DEFAULTSIZE)
            self._icon = icon

            data = NOTIFYICONDATAW()
            data.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            data.hWnd = self._hwnd
            data.uID = 1
            data.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
            data.uCallbackMessage = WM_TRAY
            data.hIcon = icon
            data.szTip = self._title[:127]
            self._data = data
            if not shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(data)):
                _log("Shell_NotifyIcon вернул 0")
            else:
                _log(f"иконка создана, hwnd={self._hwnd}")

            self._alive = True
            self._ready.set()

            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))

            self._alive = False
            _log("цикл сообщений трея завершён")
        except Exception as exc:  # noqa: BLE001
            _log(f"поток трея упал: {exc!r}")
            self._ready.set()

    # --- оконная процедура ---------------------------------------------------
    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_TRAY:
                event = lparam & 0xFFFF
                if event in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                    _log("клик по иконке")
                    self._call(self._on_open)
                elif event == WM_RBUTTONUP:
                    _log("правый клик по иконке")
                    self._show_menu()
                return 0
            if self._taskbar_created and msg == self._taskbar_created:
                # Explorer перезапустился — возвращаем иконку на место
                try:
                    self._shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self._data))
                    _log("Explorer перезапущен: иконка восстановлена")
                except Exception:  # noqa: BLE001
                    pass
                return 0
            if msg == WM_STOP:
                self._remove_icon()
                self._user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                self._user32.PostQuitMessage(0)
                return 0
        except Exception as exc:  # noqa: BLE001
            _log(f"wndproc ошибка: {exc!r}")
        return self._user32.DefWindowProcW(hwnd, msg, wparam, lparam)

    # --- действия ------------------------------------------------------------
    def _call(self, callback) -> None:
        try:
            callback()
        except Exception as exc:  # noqa: BLE001
            _log(f"колбэк трея упал: {exc!r}")

    def _show_menu(self) -> None:
        user32 = self._user32
        menu = user32.CreatePopupMenu()
        if not menu:
            return
        items = self._menu_items() if callable(self._menu_items) else (self._menu_items or [])
        user32.AppendMenuW(menu, MF_STRING, 1, "Открыть Искру")
        if items:
            user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            for index, item in enumerate(items, start=10):
                label, _callback = item[0], item[1]
                enabled = item[2] if len(item) > 2 else True
                user32.AppendMenuW(menu, MF_STRING if enabled else MF_GRAYED, index, label)
        user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
        user32.AppendMenuW(menu, MF_STRING, 2, "Закрыть лаунчер")

        point = wintypes.POINT()
        user32.GetCursorPos(ctypes.byref(point))
        user32.SetForegroundWindow(self._hwnd)
        command = user32.TrackPopupMenu(menu, TPM_RETURNCMD | TPM_RIGHTBUTTON,
                                        point.x, point.y, 0, self._hwnd, None)
        user32.PostMessageW(self._hwnd, 0, 0, 0)
        user32.DestroyMenu(menu)

        if command == 1:
            self._call(self._on_open)
        elif command == 2:
            self._call(self._on_exit)
        elif command >= 10:
            index = command - 10
            items = self._menu_items() if callable(self._menu_items) else (self._menu_items or [])
            if 0 <= index < len(items):
                self._call(items[index][1])

    def _remove_icon(self) -> None:
        if self._data is None:
            return
        try:
            self._shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._data))
            _log("иконка снята")
        except Exception:  # noqa: BLE001
            pass

    # --- API -----------------------------------------------------------------
    def update_tooltip(self, text: str) -> None:
        if not self._alive or self._data is None:
            return
        self._data.szTip = text[:127]
        self._data.uFlags = NIF_TIP
        try:
            self._shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(self._data))
        except Exception:  # noqa: BLE001
            pass

    def rehook(self) -> None:
        """Совместимость со старым кодом: окно трея отдельное, ничего не нужно."""

    def remove(self) -> None:
        if not self._alive or not self._hwnd:
            return
        try:
            self._user32.PostMessageW(self._hwnd, WM_STOP, 0, 0)
        except Exception:  # noqa: BLE001
            pass
        self._alive = False
