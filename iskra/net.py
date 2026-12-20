"""HTTP-клиент: прокси из системы, keep-alive, ретраи, проверка sha1."""

from __future__ import annotations

import base64
import http.client
import json
import os
import socket
import ssl
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

from . import USER_AGENT
from .util import Cancelled, CancelToken, ensure_dir, file_matches, sha1_file

_SSL_CONTEXT = ssl.create_default_context()
CONNECT_TIMEOUT = 8.0


class NetworkError(Exception):
    def __init__(self, message: str, permanent: bool = False, status: int | None = None) -> None:
        super().__init__(message)
        self.permanent = permanent
        self.status = status


class Net:
    """Общий сетевой клиент.

    Учитывает системный прокси (переменные окружения и настройки Windows) —
    без этого часть хостов может быть недоступна напрямую.
    """

    def __init__(self, user_agent: str = USER_AGENT, timeout: int = 30) -> None:
        self.user_agent = user_agent
        self.timeout = timeout
        self._local = threading.local()
        self._proxy_lock = threading.Lock()
        self._proxies: dict | None = None

    # --- прокси ---------------------------------------------------------
    def proxies(self, force: bool = False) -> dict:
        with self._proxy_lock:
            if self._proxies is None or force:
                env_proxy = os.environ.get("ISKRA_PROXY")
                if env_proxy:
                    self._proxies = {"http": env_proxy, "https": env_proxy}
                elif os.environ.get("ISKRA_NO_PROXY") in ("1", "true", "yes"):
                    self._proxies = {}
                else:
                    try:
                        self._proxies = dict(urllib.request.getproxies() or {})
                    except Exception:  # noqa: BLE001
                        self._proxies = {}
            return self._proxies

    def _proxy_for(self, host: str) -> str | None:
        proxy = self.proxies().get("https") or self.proxies().get("http")
        if not proxy:
            return None
        try:
            if urllib.request.proxy_bypass(host):
                return None
        except Exception:  # noqa: BLE001
            pass
        return proxy

    @staticmethod
    def _parse_proxy(proxy: str) -> tuple[str, int, str | None]:
        if "://" not in proxy:
            proxy = "http://" + proxy
        parts = urlsplit(proxy)
        host = parts.hostname or "127.0.0.1"
        port = parts.port or 8080
        auth = None
        if parts.username:
            raw = f"{unquote(parts.username)}:{unquote(parts.password or '')}"
            auth = "Basic " + base64.b64encode(raw.encode("utf-8")).decode("ascii")
        return host, port, auth

    # --- пул соединений ---------------------------------------------------
    def _pool(self) -> dict:
        pool = getattr(self._local, "pool", None)
        if pool is None:
            pool = {}
            self._local.pool = pool
        return pool

    def _connect_socket(self, host: str, port: int, timeout: float, tls_host: str | None = None):
        """Перебирает адреса хоста: часть IP может принимать TCP, но не отвечать на TLS."""
        try:
            infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
        except OSError as exc:
            raise NetworkError(f"DNS: {host}: {exc}") from exc
        last_error: Exception | None = None
        for family, socktype, proto, _canon, address in infos:
            sock = None
            try:
                sock = socket.socket(family, socktype, proto)
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                sock.settimeout(min(timeout, CONNECT_TIMEOUT))
                sock.connect(address)
                if tls_host is not None:
                    sock.settimeout(min(timeout, 15.0))
                    sock = _SSL_CONTEXT.wrap_socket(sock, server_hostname=tls_host)
                sock.settimeout(timeout)
                return sock
            except (OSError, ssl.SSLError) as exc:
                last_error = exc
                if sock is not None:
                    try:
                        sock.close()
                    except OSError:
                        pass
        raise NetworkError(f"Нет соединения с {host}: {last_error}")

    def _connection(self, scheme: str, host: str, port: int):
        key = (scheme, host, port)
        pool = self._pool()
        conn = pool.get(key)
        if conn is not None:
            return conn

        secure = scheme == "https"
        proxy = self._proxy_for(host)
        if proxy:
            proxy_host, proxy_port, auth = self._parse_proxy(proxy)
            cls = http.client.HTTPSConnection if secure else http.client.HTTPConnection
            kwargs = {"timeout": self.timeout}
            if secure:
                kwargs["context"] = _SSL_CONTEXT
            conn = cls(proxy_host, proxy_port, **kwargs)
            conn.set_tunnel(host, port, headers={"Proxy-Authorization": auth} if auth else None)
            try:
                conn.connect()
            except (OSError, http.client.HTTPException, ssl.SSLError) as exc:
                try:
                    conn.close()
                except Exception:  # noqa: BLE001
                    pass
                raise NetworkError(f"Прокси {proxy_host}:{proxy_port}: {exc}") from exc
        else:
            cls = http.client.HTTPSConnection if secure else http.client.HTTPConnection
            kwargs = {"timeout": self.timeout}
            if secure:
                kwargs["context"] = _SSL_CONTEXT
            conn = cls(host, port, **kwargs)
            conn.sock = self._connect_socket(host, port, self.timeout, tls_host=host if secure else None)

        pool[key] = conn
        return conn

    def _drop(self, scheme: str, host: str, port: int) -> None:
        conn = self._pool().pop((scheme, host, port), None)
        if conn is not None:
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass

    def close(self) -> None:
        for conn in list(self._pool().values()):
            try:
                conn.close()
            except Exception:  # noqa: BLE001
                pass
        self._pool().clear()

    # --- один запрос (с редиректами) ---------------------------------------
    def _open(self, url: str, headers: dict | None = None):
        target = url
        for _hop in range(8):
            parts = urlsplit(target)
            scheme = parts.scheme or "https"
            host = parts.hostname
            if not host:
                raise NetworkError(f"Некорректный URL: {url}", permanent=True)
            port = parts.port or (443 if scheme == "https" else 80)
            path = parts.path or "/"
            if parts.query:
                path += "?" + parts.query
            merged = {
                "User-Agent": self.user_agent,
                "Accept": "*/*",
                "Accept-Encoding": "identity",
                "Connection": "keep-alive",
            }
            merged.update(headers or {})
            conn = self._connection(scheme, host, port)
            try:
                conn.request("GET", path, headers=merged)
                response = conn.getresponse()
            except (http.client.HTTPException, OSError):
                self._drop(scheme, host, port)
                raise
            if response.status in (301, 302, 303, 307, 308):
                location = response.getheader("Location")
                response.read()
                if not location:
                    raise NetworkError("Редирект без Location", permanent=True)
                target = urljoin(target, location)
                continue
            if response.status >= 400:
                response.read(1024)
                self._drop(scheme, host, port)
                raise NetworkError(
                    f"HTTP {response.status}: {url}",
                    permanent=response.status < 500,
                    status=response.status,
                )
            return response
        raise NetworkError(f"Слишком много редиректов: {url}", permanent=True)

    def get_bytes(self, url: str, attempts: int = 4, token: CancelToken | None = None,
                  headers: dict | None = None) -> bytes:
        last: Exception | None = None
        for attempt in range(attempts):
            if token is not None:
                token.raise_if_cancelled()
            parts = urlsplit(url)
            try:
                response = self._open(url, headers)
                try:
                    return response.read()
                except (http.client.HTTPException, OSError):
                    self._drop(parts.scheme, parts.hostname or "", parts.port or 443)
                    raise
            except NetworkError as exc:
                if exc.permanent:
                    raise
                last = exc
            except (http.client.HTTPException, OSError, socket.timeout) as exc:
                last = exc
            time.sleep(0.4 * (attempt + 1))
        raise NetworkError(f"Не удалось получить {url}: {last}")

    def get_json(self, url: str, attempts: int = 4, token: CancelToken | None = None,
                 headers: dict | None = None):
        merged = {"Accept": "application/json"}
        if headers:
            merged.update(headers)
        raw = self.get_bytes(url, attempts=attempts, token=token, headers=merged)
        return json.loads(raw.decode("utf-8-sig"))

    # --- файлы --------------------------------------------------------------
    def download(self, url: str, dest, sha1: str | None = None, size: int | None = None,
                 on_bytes=None, token: CancelToken | None = None, attempts: int = 4) -> Path:
        dest = Path(dest)
        ensure_dir(dest.parent)
        if sha1 and dest.exists() and file_matches(dest, sha1, size):
            if on_bytes and size:
                on_bytes(int(size))
            return dest
        part = dest.with_name(dest.name + ".part")
        last: Exception | None = None
        for attempt in range(attempts):
            if token is not None:
                token.raise_if_cancelled()
            parts = urlsplit(url)
            try:
                response = self._open(url)
                written = 0
                with open(part, "wb") as fh:
                    while True:
                        if token is not None:
                            token.raise_if_cancelled()
                        block = response.read(1 << 16)
                        if not block:
                            break
                        fh.write(block)
                        written += len(block)
                        if on_bytes:
                            on_bytes(len(block))
                if size is not None and written != int(size):
                    raise NetworkError(f"Размер не совпал: {written} != {size}")
                if sha1 and sha1_file(part) != sha1.lower():
                    raise NetworkError("sha1 не совпал")
                os.replace(part, dest)
                return dest
            except Cancelled:
                try:
                    os.unlink(part)
                except OSError:
                    pass
                raise
            except NetworkError as exc:
                last = exc
                try:
                    os.unlink(part)
                except OSError:
                    pass
                if exc.permanent:
                    raise
            except (http.client.HTTPException, OSError, socket.timeout) as exc:
                last = exc
                try:
                    os.unlink(part)
                except OSError:
                    pass
            self._drop(parts.scheme, parts.hostname or "", parts.port or 443)
            time.sleep(0.4 * (attempt + 1))
        raise NetworkError(f"Не удалось скачать {url}: {last}")
