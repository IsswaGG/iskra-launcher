"""Минимальный клиент Discord Rich Presence (без сторонних библиотек)."""

from __future__ import annotations

import json
import os
import struct
import sys
import time
import uuid

OP_HANDSHAKE = 0
OP_FRAME = 1
OP_CLOSE = 2
OP_PING = 3
OP_PONG = 4

PIPE_NAMES = [rf"\\.\pipe\discord-ipc-{index}" for index in range(10)]


class RichPresence:
    """Пишет активность в локальный Discord через named pipe."""

    def __init__(self, client_id: str) -> None:
        self.client_id = str(client_id or "").strip()
        self._handle = None
        self._last_payload = None
        self._last_attempt = 0.0
        self._started = int(time.time())

    # --- низкий уровень -----------------------------------------------------
    def _connect(self) -> bool:
        if not sys.platform.startswith("win"):
            return False
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        kernel32.CreateFileW.restype = wintypes.HANDLE
        kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                         ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                                         wintypes.HANDLE]
        for name in PIPE_NAMES:
            handle = kernel32.CreateFileW(name, 0xC0000000, 0, None, 3, 0, None)
            if handle and handle != wintypes.HANDLE(-1).value:
                self._handle = handle
                self._send(OP_HANDSHAKE, {"v": 1, "client_id": self.client_id})
                return True
        return False

    def _send(self, opcode: int, payload: dict) -> bool:
        if self._handle is None:
            return False
        import ctypes
        from ctypes import wintypes

        data = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        frame = struct.pack("<II", opcode, len(data)) + data
        written = wintypes.DWORD(0)
        try:
            ok = ctypes.windll.kernel32.WriteFile(
                self._handle, frame, len(frame), ctypes.byref(written), None)
        except Exception:  # noqa: BLE001
            ok = 0
        if not ok:
            self.close()
            return False
        return True

    def close(self) -> None:
        if self._handle is not None:
            try:
                self._send(OP_CLOSE, {})
                import ctypes

                ctypes.windll.kernel32.CloseHandle(self._handle)
            except Exception:  # noqa: BLE001
                pass
        self._handle = None

    # --- публично -----------------------------------------------------------
    @property
    def enabled(self) -> bool:
        return bool(self.client_id) and sys.platform.startswith("win")

    def update(self, details: str, state: str = "", large_image: str = "",
               large_text: str = "") -> None:
        if not self.enabled:
            return
        activity = {
            "details": details[:128],
            "state": state[:128] or None,
            "timestamps": {"start": self._started},
            "instance": False,
        }
        if large_image or large_text:
            assets = {}
            if large_image:
                assets["large_image"] = large_image
            if large_text:
                assets["large_text"] = large_text[:128]
            activity["assets"] = assets
        activity = {key: value for key, value in activity.items() if value not in (None, "", {})}
        payload = {"cmd": "SET_ACTIVITY",
                   "args": {"pid": os.getpid(), "activity": activity},
                   "nonce": str(uuid.uuid4())}
        signature = json.dumps(activity, sort_keys=True)
        if signature == self._last_payload:
            return
        if self._handle is None:
            now = time.time()
            if now - self._last_attempt < 5:
                return
            self._last_attempt = now
            if not self._connect():
                return
        if self._send(OP_FRAME, payload):
            self._last_payload = signature

    def clear(self) -> None:
        if not self.enabled:
            return
        if self._handle is None:
            return
        self._send(OP_FRAME, {"cmd": "SET_ACTIVITY",
                              "args": {"pid": os.getpid()},
                              "nonce": str(uuid.uuid4())})
        self._last_payload = None
