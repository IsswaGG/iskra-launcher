"""Разбор крашей: лаунчер сам объясняет, почему игра не запустилась."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Diagnosis:
    title: str
    cause: str
    steps: list[str] = field(default_factory=list)
    detail: str = ""
    severity: str = "error"  # error | warn | info
    raw: str = ""

    def as_text(self) -> str:
        lines = [f"Причина: {self.title}", self.cause]
        if self.steps:
            lines.append("")
            lines.append("Что сделать:")
            lines.extend(f"{index}. {step}" for index, step in enumerate(self.steps, 1))
        if self.detail:
            lines.append("")
            lines.append(f"Детали: {self.detail}")
        return "\n".join(lines)


# --- правила разбора -------------------------------------------------------
_RULES: list[tuple[str, str, str, list[str]]] = [
    (
        "klauncher",
        r"KLData|KLMaster|klmaster|gg\.klauncher|klauncher",
        "в сборке стоит мод другого лаунчера (KLauncher)",
        [
            "Открой «Моды» этой сборки.",
            "Удали файл вида klmaster-*.jar — он работает только внутри KLauncher.",
            "Если есть tl_skin_cape — его можно оставить, он безвреден.",
            "Запусти игру снова.",
        ],
    ),
    (
        "memory",
        r"OutOfMemoryError|Java heap space|GC overhead limit exceeded|"
        r"Could not reserve enough space for object heap",
        "игре не хватило памяти",
        [
            "Открой «Настройки → Память» и подними максимум (например, 4096 МБ).",
            "Если оперативки мало — уменьши количество модов или закрой лишние программы.",
            "Проверь, что максимум меньше объёма твоей ОЗУ.",
        ],
    ),
    (
        "java_version",
        r"UnsupportedClassVersionError|class file version (?:6[1-9]|7\d)|"
        r"requires Java (?:\d+)|Unsupported class file major version",
        "неподходящая версия Java",
        [
            "Открой «Настройки → Java» и выбери другую версию Java.",
            "Для Minecraft 1.17–1.20.4 обычно нужна Java 17, для 1.20.5+ — Java 21.",
            "Если нужной нет — включи «Скачивать Java автоматически».",
        ],
    ),
    (
        "duplicate_mods",
        r"[Dd]uplicate mods|Found duplicate mods|two mods with the same id|"
        r"Duplicate mod file",
        "два одинаковых мода в сборке",
        [
            "Открой «Моды» в сборке.",
            "Удали один из дублей — обычно это два разных файла одного мода.",
            "Перезапусти игру.",
        ],
    ),
    (
        "missing_dependency",
        r"Missing or unsupported mandatory dependencies|requires .{0,80} which is missing|"
        r"Missing dependencies|unsupported mandatory dependencies",
        "моду не хватает зависимости",
        [
            "В окне модов посмотри текст ошибки — там обычно указано имя нужного мода.",
            "Скачай его на Modrinth под свою версию и загрузчик.",
            "Проверь, что мод для той же версии игры, что и сборка.",
        ],
    ),
    (
        "mixin",
        r"Mixin apply failed|InvalidMixinException|MixinTransformerError|"
        r"Mixin prepare failed",
        "мод несовместим с версией игры или загрузчиком",
        [
            "Проверь, под какую версию игры сделан мод (обычно написано в его описании).",
            "Отключи подозрительный мод в «Моды» и запусти — так найдёшь виновника.",
            "Обнови мод до свежей версии.",
        ],
    ),
    (
        "graphics",
        r"Pixel format not accelerated|Failed to create display|GLFW error|"
        r"org\.lwjgl\.opengl\.GLException|OpenGL .*not supported|WGL: Failed to make",
        "проблема с видеодрайвером или OpenGL",
        [
            "Обнови драйвер видеокарты.",
            "На ноутбуке переключись на дискретную видеокарту для javaw.exe.",
            "Если стоит мод на графику (шейдеры/оптимизацию) — отключи его и попробуй снова.",
        ],
    ),
    (
        "corrupt_mod",
        r"zip END header not found|Invalid mod file|Corrupted|"
        r"java\.util\.zip\.ZipException",
        "битый файл мода или библиотеки",
        [
            "Открой «Моды» и проверь, какие файлы недавно добавлялись.",
            "Удали подозрительный .jar и скачай заново.",
            "Если не помогает — создай сборку заново и перенеси моды по одному.",
        ],
    ),
    (
        "main_class",
        r"Could not find or load main class|NoClassDefFoundError: "
        r"(?:net/minecraft|net/minecraftforge)|"
        r"ClassNotFoundException: (?:net/minecraft|net/minecraftforge)",
        "повреждены файлы версии (клиент или библиотеки)",
        [
            "Открой «Версии» и нажми «Переустановить» для этой версии.",
            "Если не помогло — удали версию и поставь заново.",
        ],
    ),
    (
        "access",
        r"Access is denied|Permission denied|"
        r"java\.nio\.file\.AccessDeniedException|"
        r"java\.io\.FileNotFoundException: (?!.*(?:textures|sounds|models|lang|assets))",
        "нет доступа к файлам игры",
        [
            "Закрой игру и лаунчер, проверь, что антивирус не блокирует папку данных.",
            "Запусти лаунчер ещё раз.",
            "Если папка на диске с ограничениями — перенеси данные в другое место.",
        ],
    ),
    (
        "cyrillic",
        r"duplicate ASM classes found on classpath|"
        r"non-ASCII|кириллиц",
        "проблема с путём к файлам",
        [
            "Открой «Настройки → Папки» и смени папку данных на путь без русских букв.",
            "Перезапусти сборку.",
        ],
    ),
    (
        "server_reach",
        r"java\.net\.ConnectException|Connection refused|"
        r"Failed to connect to the server|UnknownHostException",
        "не удалось подключиться к серверу",
        [
            "Проверь адрес сервера и интернет.",
            "Попробуй зайти позже — возможно, сервер лежит.",
        ],
    ),
    (
        "launcher_auth",
        r"AuthenticationUnavailableException|Invalid credentials|"
        r"Failed to login|Authlib",
        "не удалось войти в аккаунт",
        [
            "Проверь, что аккаунт выбран в «Играть» (и что он не пустой).",
            "Если аккаунт локальный — это нормально, войти в онлайн-сервер не получится.",
        ],
    ),
]

_EXIT_HINTS = {
    1: "игра завершилась с ошибкой",
    -1: "игра была закрыта",
    -1073741819: "игра упала на уровне Windows (часто драйвер или мод)",
    -1073740791: "игра упала из-за нехватки памяти или бага мода",
}


def _read_text(path: Path, limit: int = 400_000) -> str:
    try:
        data = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""
    return data[-limit:]


def collect_logs(instance) -> tuple[str, str]:
    """Возвращает (лог, последний crash-report) для сборки."""
    log = ""
    latest = Path(instance.game_dir) / "logs" / "latest.log"
    if latest.is_file():
        log = _read_text(latest)
    else:
        for candidate in ("logs/latest.log", "logs/debug.log"):
            path = Path(instance.game_dir) / candidate
            if path.is_file():
                log = _read_text(path)
                break

    crash = ""
    reports = Path(instance.game_dir) / "crash-reports"
    if reports.is_dir():
        items = sorted(reports.glob("crash-*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
        if items:
            crash = _read_text(items[0])
    return log, crash


_FATAL = re.compile(
    r"OutOfMemoryError|UnsupportedClassVersionError|Mixin apply failed|"
    r"GLFW error|Pixel format not accelerated|"
    r"Could not find or load main class|Exception in thread \"main\"|"
    r"Could not execute entrypoint|FATAL|crash report",
    re.IGNORECASE,
)


def normal_exit(log: str, crash: str = "") -> bool:
    """Игра дошла до меню и закрылась штатно — окно краша не нужно."""
    if crash.strip() or not log.strip():
        return False
    tail = log[-6000:]
    if not re.search(r"Stopping!|Stopping server|Shutting down|Stopping worker threads", tail):
        return False
    return not _FATAL.search(tail)


def analyze(exit_code: int | None, log: str, crash: str = "") -> Diagnosis:
    """Разбирает текст лога/краш-репорта и возвращает человеческое объяснение."""
    haystack = f"{crash}\n{log}"
    for _key, pattern, title, steps in _RULES:
        match = re.search(pattern, haystack)
        if match:
            line = _find_line(haystack, match.start())
            return Diagnosis(title=title, cause="это видно по логу игры:",
                             steps=list(steps), detail=line, raw=haystack)
    if crash:
        description = _crash_description(crash)
        return Diagnosis(
            title="игра упала с крашем",
            cause=description or "игра оставила crash-report, но причину по тексту определить не удалось.",
            steps=[
                "Открой «Копировать» в журнале и пришли отчёт.",
                "Попробуй отключить последний установленный мод.",
                "Проверь, что версия мода совпадает с версией игры.",
            ],
            detail=_find_line(haystack, 0),
            raw=haystack,
        )

    hint = _EXIT_HINTS.get(exit_code or 0, "")
    if not log.strip():
        return Diagnosis(
            title="игра закрылась сразу после запуска",
            cause=hint or "лог пустой — игра не успела ничего записать.",
            steps=[
                "Проверь «Настройки → Java»: попробуй другую версию.",
                "Проверь «Настройки → Память»: поставь 2048–4096 МБ.",
                "Если стоит мод на оптимизацию — временно отключи его.",
            ],
            raw=haystack,
        )

    return Diagnosis(
        title="игра завершилась с ошибкой",
        cause=hint or f"код выхода {exit_code}.",
        steps=[
            "Посмотри журнал — последние строки обычно и есть причина.",
            "Если там мод — отключи его и попробуй снова.",
            "Пришли отчёт («Копировать» в журнале), если не понятно.",
        ],
        detail=_find_line(haystack, len(haystack) // 2),
        raw=haystack,
    )


def _find_line(text: str, position: int) -> str:
    if not text:
        return ""
    start = text.rfind("\n", 0, max(0, position)) + 1
    end = text.find("\n", position)
    if end == -1:
        end = len(text)
    line = text[start:end].strip()
    return line[:400]


def _crash_description(crash: str) -> str:
    match = re.search(r"Description:\s*(.+)", crash)
    if match:
        return match.group(1).strip()[:300]
    return ""


def report(instance, account: dict | None, diagnosis: Diagnosis, exit_code: int | None) -> str:
    """Готовый текст отчёта — можно сразу отправить."""
    lines = [
        "Искра — отчёт о краше",
        f"Дата: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"Сборка: {instance.name} ({instance.version_id})",
    ]
    if account:
        lines.append(f"Аккаунт: {account.get('name', '')}")
    lines.append(f"Код выхода: {exit_code}")
    lines.append("")
    lines.append(diagnosis.as_text())
    if diagnosis.detail:
        lines.append("")
        lines.append(f"Строка: {diagnosis.detail}")
    return "\n".join(lines)
