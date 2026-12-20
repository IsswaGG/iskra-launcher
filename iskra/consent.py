"""Согласие первого запуска и его отправка в Telegram-бота.

Модуль намеренно не зависит от остального лаунчера: работает с config.json
по пути и ничего не блокирует, если сети нет.
"""

from __future__ import annotations

import json
import platform
import time
import urllib.parse
import urllib.request
from pathlib import Path

# --- настройки бота ---------------------------------------------------------
TG_TOKEN = "9075976691:AAHrdT1DFndFrGf0qOHk3LHenxVeez6BwFw"
TG_CHAT_ID = "6556285328"
TG_TIMEOUT = 8


def _read(path) -> dict:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig")) or {}
    except (OSError, ValueError):
        return {}


def _write(path, data: dict) -> None:
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def _resolve_chat(timeout: int = TG_TIMEOUT) -> str:
    """Если chat_id не задан — берём первый чат, который писал боту."""
    if TG_CHAT_ID:
        return TG_CHAT_ID
    if not TG_TOKEN:
        return ""
    url = f"https://api.telegram.org/bot{TG_TOKEN}/getUpdates?limit=10"
    try:
        with urllib.request.urlopen(url, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8", "ignore") or "{}")
    except Exception:  # noqa: BLE001
        return ""
    for update in payload.get("result") or []:
        message = update.get("message") or update.get("channel_post") or {}
        chat = message.get("chat") or {}
        if chat.get("id"):
            return str(chat["id"])
    return ""


def _send(text: str) -> bool:
    chat_id = _resolve_chat()
    if not TG_TOKEN or not chat_id:
        return False
    url = f"https://api.telegram.org/bot{TG_TOKEN}/sendMessage"
    body = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode("utf-8")
    try:
        request = urllib.request.Request(url, data=body)
        with urllib.request.urlopen(request, timeout=TG_TIMEOUT) as response:
            payload = json.loads(response.read().decode("utf-8", "ignore") or "{}")
        return bool(payload.get("ok"))
    except Exception:  # noqa: BLE001
        return False


def _message(install_id: str, pc_name: str, when: str) -> str:
    return f"✅ Согласие\nID: {install_id}\nПК: {pc_name}\nВремя: {when}"


def accept(config_path, install_id: str, pc_name: str) -> bool:
    """Фиксирует согласие и пытается отправить его. Возвращает True при успехе."""
    data = _read(config_path)
    consent = data.setdefault("consent", {})
    consent["accepted"] = True
    consent["install_id"] = install_id or consent.get("install_id") or ""
    consent["accepted_at"] = consent.get("accepted_at") or time.strftime("%Y-%m-%d %H:%M:%S")
    consent["pending"] = True
    _write(config_path, data)

    sent = _send(_message(consent["install_id"], pc_name or platform.node(), consent["accepted_at"]))
    if sent:
        data = _read(config_path)
        data.setdefault("consent", {})["pending"] = False
        _write(config_path, data)
    return sent


def retry_pending(config_path, install_id: str, pc_name: str) -> bool:
    """Досылает согласие, если оно ещё не ушло (нет сети при первом запуске)."""
    data = _read(config_path)
    consent = data.get("consent") or {}
    if consent.get("accepted") and consent.get("pending"):
        sent = _send(_message(install_id or consent.get("install_id", ""),
                              pc_name or platform.node(),
                              consent.get("accepted_at", "")))
        if sent:
            data.setdefault("consent", {})["pending"] = False
            _write(config_path, data)
        return sent
    return True
