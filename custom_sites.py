"""Only user-entered site origins, never request options or arbitrary probe rules."""
import re
from urllib.parse import urlsplit


def site(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 300:
        raise ValueError("Введите домен сайта.")
    value = value.strip()
    if any(c.isspace() or not c.isprintable() or c in "@?#\\" for c in value):
        raise ValueError("Введите домен без логина, параметров и фрагмента.")
    try:
        parts = urlsplit(value if "://" in value else "https://" + value)
        host = (parts.hostname or "").encode("idna").decode("ascii").lower()
    except (UnicodeError, ValueError):
        raise ValueError("Проверьте домен.") from None
    if parts.scheme not in ("http", "https") or ":" in parts.netloc or parts.path not in ("", "/"):
        raise ValueError("Нужен домен без пути и порта, например example.com.")
    labels = host.split(".")
    if (len(host) > 253 or len(labels) < 2
            or not re.fullmatch(r"[a-z]{2,63}|xn--[a-z0-9-]+", labels[-1])
            or labels[-1] in {"localhost", "local", "internal", "lan", "home", "invalid", "test"}
            or any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", s) for s in labels)):
        raise ValueError("Укажите доменное имя сайта, например example.com.")
    origin = parts.scheme + "://" + host
    return {"id": "site:" + origin, "url": origin + "/", "custom": True,
            "name": host if parts.scheme == "https" else origin}


def sites(values):
    if not isinstance(values, list):
        raise ValueError("Некорректный список сайтов.")
    items = [site(value) for value in values]
    if len({s["id"] for s in items}) != len(items):
        raise ValueError("Сайт уже есть в списке.")
    return items
