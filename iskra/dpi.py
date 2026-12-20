"""DPI-фикс для Java 8 на Windows.

Java 8 не считает себя DPI-aware, поэтому при масштабе Windows 125–200 %
создаёт окно больше экрана — в полноэкранном режиме картинка уезжает
в левый верхний угол. Лечится флагом совместимости HIGHDPIAWARE для javaw.exe.
"""

from __future__ import annotations

import sys
from pathlib import Path

LAYERS_KEY = r"Software\Microsoft\Windows NT\CurrentVersion\AppCompatFlags\Layers"
FLAG = "HIGHDPIAWARE"


def supported() -> bool:
    return sys.platform.startswith("win")


def _read_flags(exe: Path) -> str:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, LAYERS_KEY) as key:
            value, _kind = winreg.QueryValueEx(key, str(exe))
            return str(value or "")
    except OSError:
        return ""


def ensure_high_dpi(exe) -> bool:
    """Ставит флаг совместимости. Возвращает True, если что-то изменилось."""
    if not supported():
        return False
    exe = Path(exe)
    if not exe.is_file():
        return False
    current = _read_flags(exe)
    tokens = current.split()
    if FLAG in tokens:
        return False
    if not tokens:
        tokens = ["~"]
    elif tokens[0] != "~":
        tokens.insert(0, "~")
    tokens.append(FLAG)
    value = " ".join(tokens)
    import winreg

    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, LAYERS_KEY, 0, winreg.KEY_WRITE) as key:
            winreg.SetValueEx(key, str(exe), 0, winreg.REG_SZ, value)
        return True
    except OSError:
        return False


def remove_high_dpi(exe) -> bool:
    """Убирает только наш флаг, остальные настройки совместимости не трогает."""
    if not supported():
        return False
    exe = Path(exe)
    current = _read_flags(exe)
    tokens = [token for token in current.split() if token != FLAG]
    import winreg

    try:
        if tokens in ([], ["~"]):
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, LAYERS_KEY, 0,
                                winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, str(exe))
            return True
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, LAYERS_KEY, 0,
                            winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, str(exe), 0, winreg.REG_SZ, " ".join(tokens))
        return True
    except OSError:
        return False


def java8_fix(java_info: dict) -> bool:
    """Применяет фикс, если это Java 8 на Windows."""
    if not supported():
        return False
    try:
        major = int((java_info or {}).get("major") or 0)
    except (TypeError, ValueError):
        major = 0
    if major != 8:
        return False
    launch = (java_info or {}).get("launch")
    if not launch:
        return False
    return ensure_high_dpi(launch)
