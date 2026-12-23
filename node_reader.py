"""On-demand desktop node preview. No network, persistence or route control."""
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import unicodedata

_LOCK = threading.Lock()
_ERRORS = {
    "MISSING": "Откройте окно поддерживаемого клиента со списком серверов.",
    "MINIMIZED": "Разверните окно клиента и повторите чтение.",
    "LAYOUT": "Список не распознан. Разверните окно клиента со списком серверов.",
    "CHANGED": "Окно изменилось. Повторите чтение, не перемещая окно.",
    "SCROLL": "Прокрутка недоступна. Проверьте окно клиента.",
    "RESTORE": "Не удалось восстановить положение списка. Проверьте окно клиента.",
    "OCR": "Для чтения нужен русский модуль распознавания текста Windows.",
    "BUSY": "Список уже считывается.",
    "TIMEOUT": "Чтение заняло слишком много времени. Проверьте положение списка.",
    "UNSUPPORTED": "Чтение доступно только в Windows.",
    "FAILED": "Не удалось прочитать список. Проверьте доступность Windows OCR и PowerShell.",
}


def _error(code):
    return {"ok": False, "error": _ERRORS.get(code, _ERRORS["FAILED"])}


def _key(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def _label(text):
    if not isinstance(text, str) or len(text) > 96 or re.search(
        r"://|@|[a-zA-Z0-9]{20}|[\x00-\x1f\u202a-\u202e\u2066-\u2069]", text
    ):
        return ""
    return text.strip()


def _overlap(previous, page):
    """UIA anchors can move or be recycled. Require independent text matches."""
    pitch = page["pitch"]
    if pitch <= 0 or previous["pitch"] != pitch:
        return None
    shift = (previous["anchor"] - page["anchor"] + page["first"] - previous["first"]) / pitch
    if shift < -0.2 or abs(shift - round(shift)) > 0.2:
        return None
    a, b = previous["rows"], page["rows"]
    size = len(a) - round(shift)
    if not 3 <= size <= min(len(a), len(b)):
        return None
    matched = {_key(x["label"]) for x, y in zip(a[-size:], b)
               if x["label"] and _key(x["label"]) == _key(y["label"])}
    if len(matched) < 3 or len(matched) < 0.6 * size:
        return None
    return size


def _numbered_variants(row):
    """Keep the original suffix. A different number is never a spelling correction."""
    match = re.fullmatch(r"(.+)(\s\d+\+?)", row["label"])
    if not match:
        return []
    stem, suffix = match.groups()
    alt = _label(row.get("alternate"))
    if not alt.endswith(suffix):
        return []
    return [stem, alt[:-len(suffix)], suffix]


def preview(data):
    if "error" in data:
        return _error(data["error"])
    pages = data["pages"]
    if not pages or any(not p["rows"] for p in pages):
        return _error("LAYOUT")
    rows = []
    partial = len(pages) == 1
    for i, page in enumerate(pages):
        for row in page["rows"]:
            row["label"] = _label(row["label"])
            row["uncertain"] = not row["label"]
        overlap = 0
        if i:
            overlap = _overlap(pages[i - 1], page)
            if overlap is None:
                partial = True
                break
            for old, new in zip(rows[-overlap:], page["rows"]):
                if old["marked"] != new["marked"]:
                    return _error("CHANGED")
                if not old["label"]:
                    old.update(new)
                elif new["label"] and _key(old["label"]) != _key(new["label"]):
                    variant = _numbered_variants(new)
                    if not variant or _key(variant[1] + variant[2]) != _key(old["label"]):
                        old["uncertain"] = True
                        partial = True
        rows.extend(page["rows"][overlap:])
    if not any(row["label"] for row in rows):
        return _error("LAYOUT")
    # For rows seen once, prefer an OCR spelling only when it matches an
    # independently observed unnumbered name. Keep the verification warning.
    names = {_key(row["label"]) for row in rows if not row["uncertain"]}
    for row in rows:
        variant = _numbered_variants(row)
        if variant:
            stem, alt, suffix = variant
            if _key(stem) not in names and _key(alt) in names:
                row["label"] = alt + suffix
                row["uncertain"] = True
    partial |= any(not row["label"] for row in rows)
    marked = [i for i, row in enumerate(rows) if row["marked"]]
    active = None
    if len(marked) == 1 and not partial:
        index = marked[0]
        key = _key(rows[index]["label"])
        unique = sum(_key(row["label"]) == key for row in rows) == 1
        if unique and not rows[index]["uncertain"] and all(
            p["connected"] and [_key(x) for x in p["panel"]] == [key] for p in pages
        ):
            active = index
    return {
        "ok": True, "partial": partial, "active": active,
        "rows": [{"label": row["label"], "uncertain": row["uncertain"]} for row in rows],
    }


def read_nodes():
    if os.name != "nt":
        return _error("UNSUPPORTED")
    if not _LOCK.acquire(blocking=False):
        return _error("BUSY")
    try:
        shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
        script = Path(__file__).resolve().with_name("read_nodes.ps1")
        result = subprocess.run(
            [str(shell), "-NoLogo", "-NoProfile", "-NonInteractive", "-File", str(script)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=60, creationflags=subprocess.CREATE_NO_WINDOW,
        )
        if result.returncode or len(result.stdout) > 262144:
            return _error("FAILED")
        return preview(json.loads(result.stdout))
    except subprocess.TimeoutExpired:
        return _error("TIMEOUT")
    except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError):
        return _error("FAILED")
    finally:
        _LOCK.release()
