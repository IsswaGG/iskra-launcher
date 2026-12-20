"""Локальные (offline) аккаунты: ник + детерминированный UUID."""

from __future__ import annotations

import re
import time
import uuid as _uuid

from .util import offline_uuid

USERNAME_RE = re.compile(r"^[a-z0-9_]{3,16}$")          # по умолчанию: как примет сервер
FREE_USERNAME_RE = re.compile(r"^\S{1,32}$")            # после «снять ограничения»


class AccountError(Exception):
    pass


class Accounts:
    def __init__(self, settings) -> None:
        self.settings = settings
        data = settings.data
        data.setdefault("accounts", [])
        data.setdefault("current_account", "")

    # --- список -------------------------------------------------------
    def all(self) -> list[dict]:
        out = []
        for item in self.settings.data.get("accounts", []):
            if isinstance(item, dict) and item.get("name") and item.get("uuid"):
                out.append(item)
        return out

    def current(self) -> dict | None:
        wanted = str(self.settings.data.get("current_account") or "")
        items = self.all()
        for item in items:
            if item["uuid"] == wanted:
                return item
        return items[0] if items else None

    def get(self, uuid: str) -> dict | None:
        for item in self.all():
            if item['uuid'] == uuid:
                return item
        return None

    def select(self, uuid: str) -> None:
        if any(item["uuid"] == uuid for item in self.all()):
            self.settings.data["current_account"] = uuid
            self.settings.save()

    # --- изменение ----------------------------------------------------
    def add(self, username: str, unrestricted: bool = False) -> dict:
        username = (username or "").strip()
        pattern = FREE_USERNAME_RE if unrestricted else USERNAME_RE
        if not pattern.match(username):
            if unrestricted:
                raise AccountError("Ник: от 1 до 32 символов, без пробелов")
            raise AccountError("Ник: 3–16 символов, только a-z, 0–9 и _")
        for item in self.all():
            if item["name"].lower() == username.lower():
                raise AccountError("Такой ник уже добавлен")
        account = {
            "name": username,
            "uuid": offline_uuid(username),
            "type": "offline",
            "created": int(time.time()),
        }
        if unrestricted:
            account["unrestricted"] = True
        self.settings.data.setdefault("accounts", []).append(account)
        if not self.settings.data.get("current_account"):
            self.settings.data["current_account"] = account["uuid"]
        self.settings.save()
        return account

    def remove(self, uuid: str) -> None:
        items = [i for i in self.settings.data.get("accounts", []) if i.get("uuid") != uuid]
        self.settings.data["accounts"] = items
        if self.settings.data.get("current_account") == uuid:
            self.settings.data["current_account"] = items[0]["uuid"] if items else ""
        self.settings.save()

    def rename(self, uuid: str, new_name: str, unrestricted: bool = False) -> dict:
        new_name = (new_name or "").strip()
        pattern = FREE_USERNAME_RE if unrestricted else USERNAME_RE
        if not pattern.match(new_name):
            if unrestricted:
                raise AccountError("Ник: от 1 до 32 символов, без пробелов")
            raise AccountError("Ник: 3–16 символов, только a-z, 0–9 и _")
        for item in self.settings.data.get("accounts", []):
            if item.get("uuid") == uuid:
                item["name"] = new_name
                item["uuid"] = offline_uuid(new_name)
                if unrestricted:
                    item["unrestricted"] = True
                else:
                    item.pop("unrestricted", None)
                if self.settings.data.get("current_account") == uuid:
                    self.settings.data["current_account"] = item["uuid"]
                self.settings.save()
                return item
        raise AccountError("Аккаунт не найден")

    def set_unrestricted(self, uuid: str, value: bool) -> None:
        for item in self.settings.data.get("accounts", []):
            if item.get("uuid") == uuid or item.get("name") == uuid:
                if value:
                    item["unrestricted"] = True
                else:
                    item.pop("unrestricted", None)
                self.settings.save()
                return
