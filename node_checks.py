"""Isolated checks for the currently selected client entry. No route changes."""
from threading import Lock

import node_reader
from checker import Checker, normalize_region
from config import config, validated_services
from proxy_port import proxy_target

_run_lock = Lock()


def _confirmed(label):
    snapshot = node_reader.read_nodes()
    index = snapshot.get("active")
    if not snapshot.get("ok") or snapshot.get("partial") or type(index) is not int:
        return False
    rows = snapshot["rows"]
    return (0 <= index < len(rows) and not rows[index]["uncertain"]
            and rows[index]["label"] == label)


def _check(checker, key, services, formatter):
    if key == "ip":
        result = checker.get_ip_info()
        region = normalize_region(result) if result.get("success") else {}
        status = " · ".join(filter(None, [region.get("ip"), region.get("country")]))
        ok = bool(status)
    elif key == "dns":
        result = checker.check_dns()
        status, ok = result.get("status"), bool(result.get("success"))
    else:
        result = checker.check_service(services[key])
        # Do not reuse the previous route's country or diagnostic snapshot.
        formatted = formatter(result, None)
        status = formatted["status"]
        ok = formatted["badge"] == "badge-success"
    return {"status": status or ("OK" if ok else "Нет данных"), "ok": ok,
            "latency": result.get("latency_ms")}


def run(label, checks, port, formatter):
    services = {s["id"]: s for s in validated_services(config.SERVICES)}
    allowed = {"ip", "dns", *services}
    if (not isinstance(label, str) or not label.strip() or len(label) > 96
            or not isinstance(checks, list) or not checks or len(checks) > len(allowed)
            or not all(isinstance(k, str) and k in allowed for k in checks)
            or len(set(checks)) != len(checks)):
        return {"ok": False, "error": "Выберите сервер и хотя бы одну доступную проверку."}
    if type(port) is not int or not 1 <= port <= 65535:
        return {"ok": False, "error": "Укажите порт прокси от 1 до 65535."}
    if not _run_lock.acquire(blocking=False):
        return {"ok": False, "error": "Проверка ноды уже идёт."}
    try:
        if not _confirmed(label):
            return {"ok": False, "error": "Активная нода не подтверждена. Обновите список."}
        target = proxy_target(port, host=config.PROXY_HOST, mode="proxy")
        if not target.get("port_open") or not target.get("proxy_url") or target["port"] != port:
            return {"ok": False, "error": "Порт недоступен. Проверьте порт клиента."}
        checker = Checker(mode="proxy", proxy_url=target["proxy_url"])
        results = {}
        try:
            for key in checks:
                try:
                    results[key] = _check(checker, key, services, formatter)
                except Exception:
                    results[key] = {"ok": False, "status": "Ошибка проверки"}
        finally:
            checker.close()
        if not _confirmed(label):
            return {"ok": False, "error": "Выбор изменился или не подтверждён. Результаты отброшены."}
        return {"ok": True, "results": results}
    except Exception:
        return {"ok": False, "error": "Не удалось проверить ноду. Обновите список."}
    finally:
        _run_lock.release()
