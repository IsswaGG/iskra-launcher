"""Modrinth: поиск модов, установка, список версий."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote, urlencode

from .net import NetworkError
from .util import CancelToken, ensure_dir

API = "https://api.modrinth.com/v2"
USER_AGENT = "IskraLauncher/1.0.0 (minecraft launcher)"


class ModrinthError(Exception):
    pass


def _get(net, path: str, params: dict | None = None, token: CancelToken | None = None):
    url = API + path
    if params:
        url += "?" + urlencode(params, quote_via=quote)
    try:
        return net.get_json(url, token=token, headers={"User-Agent": USER_AGENT})
    except NetworkError as exc:
        raise ModrinthError(f"Modrinth: {exc}") from exc


def search(net, query: str = "", mc_version: str | None = None, loader: str | None = None,
           limit: int = 20, offset: int = 0, project_type: str = "mod",
           token: CancelToken | None = None) -> dict:
    facets = [[f"project_type:{project_type}"]]
    if mc_version:
        facets.append([f"versions:{mc_version}"])
    if loader and loader != "vanilla":
        facets.append([f"categories:{loader}"])
    return _get(net, "/search", {
        "query": query,
        "limit": limit,
        "offset": offset,
        "facets": json.dumps(facets),
    }, token=token)


def project_versions(net, project_id: str, mc_version: str | None = None,
                     loader: str | None = None, token: CancelToken | None = None) -> list[dict]:
    params = {}
    if mc_version:
        params["game_versions"] = json.dumps([mc_version])
    if loader and loader != "vanilla":
        params["loaders"] = json.dumps([loader])
    data = _get(net, f"/project/{project_id}/version", params, token=token)
    return data if isinstance(data, list) else []


def pick_file(version: dict) -> dict | None:
    files = version.get("files") or []
    primary = [item for item in files if item.get("primary")]
    pool = primary or files
    for item in pool:
        if str(item.get("filename", "")).endswith(".jar"):
            return item
    return pool[0] if pool else None


def install_mod(net, project_id: str, mods_dir: Path, mc_version: str, loader: str,
                token: CancelToken | None = None, on_bytes=None) -> Path:
    versions = project_versions(net, project_id, mc_version, loader, token=token)
    if not versions:
        raise ModrinthError("Нет версии, совместимой с этой сборкой")
    version = versions[0]
    item = pick_file(version)
    if not item:
        raise ModrinthError("У версии нет файлов")
    ensure_dir(mods_dir)
    dest = mods_dir / str(item.get("filename") or f"{project_id}.jar")
    hashes = item.get("hashes") or {}
    net.download(item["url"], dest, sha1=hashes.get("sha1"), size=item.get("size"),
                 token=token, on_bytes=on_bytes)
    return dest


def project_info(net, project_id: str, token: CancelToken | None = None) -> dict:
    return _get(net, f"/project/{project_id}", None, token=token)


def install_with_dependencies(net, project_id: str, mods_dir: Path, mc_version: str,
                              loader: str, token: CancelToken | None = None,
                              limit: int = 12) -> list[dict]:
    """Ставит мод и все обязательные зависимости (рекурсивно)."""
    ensure_dir(mods_dir)
    plan: list[dict] = []
    seen: set[str] = set()

    def walk(target: str, depth: int = 0) -> None:
        if target in seen or len(plan) >= limit:
            return
        seen.add(target)
        versions = project_versions(net, target, mc_version, loader, token=token)
        if not versions:
            return
        version = versions[0]
        item = pick_file(version)
        if item:
            dest = mods_dir / str(item.get("filename") or f"{target}.jar")
            if not dest.is_file():
                hashes = item.get("hashes") or {}
                net.download(item["url"], dest, sha1=hashes.get("sha1"),
                             size=item.get("size"), token=token)
            try:
                title = project_info(net, target).get("title") or target
            except Exception:  # noqa: BLE001
                title = target
            plan.append({"id": target, "name": title, "file": dest.name})
        if depth >= 3:
            return
        for dep in version.get("dependencies") or []:
            if (dep.get("dependency_type") or "") != "required":
                continue
            dep_id = dep.get("project_id")
            if dep_id:
                walk(str(dep_id), depth + 1)

    walk(project_id)
    return plan
