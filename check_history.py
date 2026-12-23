"""Bounded local snapshots of full runs. Never serialize raw checker responses."""
from contextlib import closing, contextmanager
from datetime import datetime
import json
import sqlite3

LIMIT = 50


def snapshot(run):
    ip = run["ip_info"]
    dns = run["dns_info"]
    target = run.get("target") or {}
    return {
        "time": datetime.now().astimezone().isoformat(timespec="seconds"),
        "mode": target.get("mode"),
        "port": target.get("port") if target.get("mode") == "proxy" else None,
        "ip_ok": bool(ip.get("success")),
        "country": ip.get("country"),
        "latency": ip.get("latency"),
        "dns": {key: dns.get(key) for key in ("success", "status", "latency")},
        "services": [
            {key: item.get(key) for key in (
                "id", "name", "status", "badge", "code", "latency", "country", "country_source"
            )}
            for item in run["results"]
        ],
    }


class History:
    def __init__(self, path):
        self.path = path

    @contextmanager
    def _db(self):
        if self.path is None:
            raise OSError("Local storage unavailable")
        with closing(sqlite3.connect(self.path, timeout=2)) as db, db:
            db.execute("PRAGMA secure_delete=ON")
            db.execute("CREATE TABLE IF NOT EXISTS custom_sites (url TEXT PRIMARY KEY NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS service_selection ("
                       "id INTEGER PRIMARY KEY CHECK(id=1), ids TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS runs ("
                       "id INTEGER PRIMARY KEY AUTOINCREMENT, label TEXT DEFAULT '', data TEXT NOT NULL)")
            yield db

    def append(self, run):
        data = json.dumps(snapshot(run), ensure_ascii=False, allow_nan=False)
        with self._db() as db:
            db.execute("INSERT INTO runs (data) VALUES (?)", (data,))
            db.execute("DELETE FROM runs WHERE id NOT IN "
                       "(SELECT id FROM runs ORDER BY id DESC LIMIT ?)", (LIMIT,))

    def entries(self):
        with self._db() as db:
            records = db.execute("SELECT id,label,data FROM runs ORDER BY id DESC LIMIT ?", (LIMIT,))
            return [dict(json.loads(data), id=key, label=label) for key, label, data in records]

    def rename(self, key, label):
        if type(key) is not int or not isinstance(label, str) or len(label) > 60:
            raise ValueError("Invalid label")
        with self._db() as db:
            if not db.execute("UPDATE runs SET label=? WHERE id=?", (label.strip(), key)).rowcount:
                raise ValueError("Missing entry")

    def clear(self):
        with self._db() as db:
            db.execute("DELETE FROM runs")

    def selected_services(self):
        with self._db() as db:
            row = db.execute("SELECT ids FROM service_selection WHERE id=1").fetchone()
        if row is None:
            return None  # Default: all services. An explicit [] means IP and DNS only.
        ids = json.loads(row[0])
        if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids):
            raise ValueError("Invalid service selection")
        return frozenset(ids)

    def custom_sites(self):
        with self._db() as db:
            return [r[0] for r in db.execute("SELECT url FROM custom_sites ORDER BY rowid")]

    def save_services(self, ids, urls):
        with self._db() as db:
            db.execute("DELETE FROM custom_sites")
            db.executemany("INSERT INTO custom_sites VALUES(?)", ((url,) for url in urls))
            db.execute("INSERT OR REPLACE INTO service_selection VALUES(1, ?)",
                       (json.dumps(ids),))
