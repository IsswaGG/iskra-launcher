"""Наигранное время и статистика по сборкам."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path


def human_duration(seconds: float) -> str:
    """Секунды → «3 ч 12 мин»."""
    total = int(seconds or 0)
    if total < 60:
        return f"{total} с"
    minutes = total // 60
    if minutes < 60:
        return f"{minutes} мин"
    hours, rest = divmod(minutes, 60)
    if hours < 24:
        return f"{hours} ч {rest} мин" if rest else f"{hours} ч"
    days, hours = divmod(hours, 24)
    return f"{days} д {hours} ч" if hours else f"{days} д"


class Stats:
    """Хранит время по сборкам: один счётчик на сборку, ники не влияют."""

    def __init__(self, paths) -> None:
        self.file: Path = Path(paths.data) / "stats.json"
        self._lock = threading.Lock()
        self._data = self._load()

    # --- хранилище ----------------------------------------------------------
    def _load(self) -> dict:
        data: dict = {}
        try:
            data = json.loads(self.file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        data.setdefault("version", 1)
        data.setdefault("total_seconds", 0.0)
        data.setdefault("instances", {})
        data.setdefault("recent", [])
        data.setdefault("active", {})
        data.setdefault("clocks", {})
        data.pop("accounts", None)
        # миграция со старого формата: часы по активным сессиям
        if data["active"] and not data["clocks"]:
            for key, item in data["active"].items():
                ident = str(item.get("instance") or "")
                started = float(item.get("started", time.time()))
                clock = data["clocks"].setdefault(ident, {"started": started, "count": 0})
                clock["started"] = min(float(clock["started"]), started)
                clock["count"] += 1
        return data

    def save(self) -> None:
        try:
            self.file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.file.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self.file)
        except OSError:
            pass

    # --- запись -------------------------------------------------------------
    def add_session(self, instance_id: str, instance_name: str, account: str,
                    seconds: float, launches: int = 1) -> None:
        seconds = float(seconds or 0)
        with self._lock:
            item = self._data["instances"].setdefault(
                instance_id, {"seconds": 0.0, "launches": 0, "last": 0})
            item["name"] = instance_name
            item["launches"] = int(item.get("launches", 0)) + int(launches)
            item["last"] = time.time()
            if seconds >= 5:
                self._data["total_seconds"] = float(self._data.get("total_seconds", 0)) + seconds
                item["seconds"] = float(item.get("seconds", 0)) + seconds
                recent = self._data.setdefault("recent", [])
                recent.insert(0, {"instance": instance_id, "name": instance_name,
                                  "account": account, "seconds": seconds,
                                  "end": time.time()})
                del recent[200:]
            self.save()

    # --- активные сессии ----------------------------------------------------
    def start_session(self, key: str, instance_id: str, instance_name: str,
                      account: str, started_at: float | None = None) -> None:
        now = float(started_at if started_at is not None else time.time())
        with self._lock:
            self._data.setdefault("active", {})[key] = {
                "instance": instance_id,
                "name": instance_name,
                "account": account,
                "started": now,
            }
            clocks = self._data.setdefault("clocks", {})
            clock = clocks.get(instance_id)
            if clock is None:
                clocks[instance_id] = {"started": now, "count": 1}
            else:
                clock["count"] = int(clock.get("count", 1)) + 1
                clock.setdefault("started", now)
            self.save()

    def finish_session(self, key: str, now: float | None = None) -> float:
        """Закрывает сессию сборки. Время добавляется, когда закрыт последний клиент.

        Возвращает добавленные секунды (0, если на сборке ещё идёт другой клиент).
        """
        end = float(now if now is not None else time.time())
        with self._lock:
            item = self._data.setdefault("active", {}).pop(key, None)
            if not item:
                return 0.0
            ident = str(item.get("instance") or "")
            name = str(item.get("name") or "")
            account = str(item.get("account") or "")
            clocks = self._data.setdefault("clocks", {})
            clock = clocks.get(ident) or {"started": end, "count": 1}
            clock["count"] = int(clock.get("count", 1)) - 1
            added = 0.0
            if clock["count"] <= 0:
                added = max(0.0, end - float(clock.get("started", end)))
                clocks.pop(ident, None)
            else:
                clocks[ident] = clock
            self.save()
        self.add_session(ident, name, account, added, launches=1)
        return added

    def close_stale_sessions(self, now: float | None = None) -> int:
        """Досчитывает сборки, чьи клиенты остались открытыми после закрытия лаунчера."""
        end = float(now if now is not None else time.time())
        pending = []
        with self._lock:
            clocks = self._data.setdefault("clocks", {})
            active = self._data.setdefault("active", {})
            for ident, clock in list(clocks.items()):
                seconds = max(0.0, end - float(clock.get("started", end)))
                launches = sum(1 for item in active.values()
                               if str(item.get("instance") or "") == ident) or 1
                name = next((str(item.get("name") or "") for item in active.values()
                             if str(item.get("instance") or "") == ident), "")
                account = next((str(item.get("account") or "") for item in active.values()
                                if str(item.get("instance") or "") == ident), "")
                pending.append((ident, name, account, seconds, launches))
            self._data["clocks"] = {}
            self._data["active"] = {}
            self.save()
        for ident, name, account, seconds, launches in pending:
            self.add_session(ident, name, account, seconds, launches=launches)
        return len(pending)

    def live_seconds(self, instance_id: str | None = None) -> float:
        """Время сборки с учётом идущих клиентов (несколько ников = один счётчик)."""
        now = time.time()
        if instance_id is not None:
            base = self.instance_seconds(instance_id)
            clock = self._data.get("clocks", {}).get(instance_id)
            if clock:
                base += max(0.0, now - float(clock.get("started", now)))
            return base
        base = self.total_seconds()
        for clock in self._data.get("clocks", {}).values():
            base += max(0.0, now - float(clock.get("started", now)))
        return base

    def live_launches(self, instance_id: str | None = None) -> int:
        if instance_id is not None:
            base = self.launches(instance_id)
            running = sum(1 for item in self._data.get("active", {}).values()
                          if item.get("instance") == instance_id)
            return base + running
        base = sum(int(item.get("launches", 0) or 0)
                   for item in self._data.get("instances", {}).values())
        return base + len(self._data.get("active", {}))

    def top_live(self, limit: int = 5, min_seconds: float = 60) -> list[tuple[str, float]]:
        """Топ сборок с учётом идущих сессий (один счётчик на сборку)."""
        now = time.time()
        totals: dict[str, float] = {}
        names: dict[str, str] = {}
        for ident, info in self._data.get("instances", {}).items():
            totals[ident] = float(info.get("seconds", 0) or 0)
            names[ident] = str(info.get("name") or ident)
        for ident, clock in self._data.get("clocks", {}).items():
            totals[ident] = totals.get(ident, 0.0) + max(0.0, now - float(clock.get("started", now)))
        ordered = sorted(totals.items(), key=lambda pair: pair[1], reverse=True)
        return [(names.get(ident, ident), seconds) for ident, seconds in ordered
                if seconds >= min_seconds][:limit]

    # --- чтение -------------------------------------------------------------
    def instance(self, instance_id: str) -> dict:
        return dict(self._data.get("instances", {}).get(instance_id) or {})

    def instance_seconds(self, instance_id: str) -> float:
        return float(self.instance(instance_id).get("seconds", 0) or 0)

    def launches(self, instance_id: str) -> int:
        return int(self.instance(instance_id).get("launches", 0) or 0)

    def total_seconds(self) -> float:
        return float(self._data.get("total_seconds", 0) or 0)

    def top(self, limit: int = 5) -> list[tuple[str, float]]:
        items = self._data.get("instances", {})
        ordered = sorted(((name, float(info.get("seconds", 0) or 0))
                          for name, info in items.items()),
                         key=lambda pair: pair[1], reverse=True)
        return ordered[:limit]

    def session_count(self) -> int:
        return len(self._data.get("recent", []))

    def reset(self) -> None:
        """Обнуляет всю статистику."""
        with self._lock:
            self._data = {"version": 1, "total_seconds": 0.0, "instances": {},
                          "recent": [], "active": {}, "clocks": {}}
            self.save()
