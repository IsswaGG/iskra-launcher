"""Проверка целостности установленной версии: клиент, библиотеки, ресурсы, нативы."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from .meta import features
from .util import CancelToken, Progress, file_matches, human_size, read_json

KIND_TITLES = {
    "client": "клиент",
    "library": "библиотека",
    "natives": "нативы",
    "asset-index": "индекс ресурсов",
    "asset": "ресурс",
    "logging": "конфиг логов",
}


@dataclass
class Issue:
    kind: str
    label: str
    path: Path
    reason: str
    size: int = 0

    def describe(self) -> str:
        return f"{KIND_TITLES.get(self.kind, self.kind)} · {self.label} — {self.reason}"


@dataclass
class Report:
    version_id: str
    quick: bool = True
    checked: int = 0
    issues: list[Issue] = field(default_factory=list)

    @property
    def broken(self) -> int:
        return len(self.issues)

    @property
    def missing_bytes(self) -> int:
        return sum(int(item.size or 0) for item in self.issues)

    @property
    def ok(self) -> bool:
        return not self.issues

    def summary(self) -> str:
        if self.ok:
            return f"Проверено {self.checked} файлов — всё на месте"
        size = human_size(self.missing_bytes) if self.missing_bytes else ""
        suffix = f", {size}" if size else ""
        return f"Проверено {self.checked}, битых {self.broken}{suffix}"


def _check_file(report: Report, kind: str, label: str, path: Path,
                sha1: str | None, size: int, quick: bool) -> None:
    report.checked += 1
    path = Path(path)
    try:
        stat = path.stat()
    except OSError:
        report.issues.append(Issue(kind, label, path, "нет файла", size))
        return
    if size and stat.st_size != int(size):
        report.issues.append(Issue(kind, label, path, "неверный размер", size))
        return
    if sha1 and not quick:
        if not file_matches(path, sha1, size):
            report.issues.append(Issue(kind, label, path, "неверный SHA-1", size))


def verify_version(meta, paths, vid: str, quick: bool = True,
                   progress: Progress | None = None,
                   token: CancelToken | None = None) -> Report:
    """Сверяет файлы версии. В быстром режиме ресурсы проверяются по размеру."""
    progress = progress or Progress()
    token = token or CancelToken()
    report = Report(version_id=vid, quick=quick)

    progress.set_stage("Проверка версии", vid)
    resolved = meta.resolve(vid, features())
    chain = meta.chain(vid)
    base_id = str(chain[-1].get("id") or vid)

    # 1. клиент
    client = resolved.client_download
    if client:
        _check_file(report, "client", f"client-{base_id}.jar",
                    paths.client_jar(base_id), client.get("sha1"),
                    int(client.get("size") or 0), quick)

    # 2. библиотеки
    progress.set_stage("Проверка библиотек")
    for index, lib in enumerate(resolved.libraries):
        if index % 25 == 0:
            token.raise_if_cancelled()
        _check_file(report, "library", lib.path, paths.library_file(lib.path),
                    lib.sha1, int(lib.size or 0), quick)

    # 3. нативы
    if resolved.natives:
        natives_dir = paths.natives_dir(resolved.id)
        report.checked += 1
        if not (natives_dir / ".complete").is_file():
            report.issues.append(Issue("natives", "natives", natives_dir,
                                       "не распакованы", 0))

    # 4. индекс ресурсов
    index_info = resolved.asset_index or {}
    index_id = str(index_info.get("id") or resolved.assets_id)
    index_file = paths.asset_index_file(index_id)
    if index_info.get("url"):
        _check_file(report, "asset-index", f"indexes/{index_id}.json", index_file,
                    index_info.get("sha1"), int(index_info.get("size") or 0), quick)

    # 5. объекты ресурсов
    objects = (read_json(index_file, {}) or {}).get("objects") or {}
    if objects:
        progress.set_stage("Проверка ресурсов", f"{len(objects)} объектов")
        progress.add_total(len(objects))
        entries = []
        seen = set()
        for name, info in objects.items():
            sha1 = (info or {}).get("hash")
            if not sha1 or sha1 in seen:
                continue
            seen.add(sha1)
            entries.append((sha1, int((info or {}).get("size") or 0), str(name)))
        token.raise_if_cancelled()

        if quick:
            for sha1, size, name in entries:
                report.checked += 1
                path = paths.asset_object(sha1)
                try:
                    actual = path.stat().st_size
                except OSError:
                    report.issues.append(Issue("asset", name, path, "нет файла", size))
                    continue
                if size and actual != size:
                    report.issues.append(Issue("asset", name, path, "неверный размер", size))
                progress.add_done(1)
        else:
            def hash_one(item):
                sha1, size, name = item
                path = paths.asset_object(sha1)
                try:
                    stat = path.stat()
                except OSError:
                    return Issue("asset", name, path, "нет файла", size)
                if size and stat.st_size != size:
                    return Issue("asset", name, path, "неверный размер", size)
                if not file_matches(path, sha1, size):
                    return Issue("asset", name, path, "неверный SHA-1", size)
                return None

            with ThreadPoolExecutor(max_workers=12) as pool:
                for result in pool.map(hash_one, entries):
                    report.checked += 1
                    progress.add_done(1)
                    if result is not None:
                        report.issues.append(result)

    # 6. конфиг логирования
    logging_client = (resolved.logging or {}).get("client") or {}
    file_info = logging_client.get("file") or {}
    if file_info.get("url"):
        _check_file(report, "logging", "log config", paths.version_log_config(resolved.id),
                    file_info.get("sha1"), int(file_info.get("size") or 0), quick)

    progress.set_stage("Проверка завершена")
    return report
