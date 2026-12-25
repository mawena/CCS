"""Historique local : relevés d'usage et événements (SQLite)."""

import json
import os
import sqlite3
import threading
from dataclasses import dataclass

from . import action_log, core

SCHEMA = """
CREATE TABLE IF NOT EXISTS samples (
    ts REAL NOT NULL, profile TEXT NOT NULL, kind TEXT NOT NULL,
    percent REAL NOT NULL, resets_at REAL
);
CREATE INDEX IF NOT EXISTS samples_idx ON samples (profile, kind, ts);
CREATE TABLE IF NOT EXISTS events (
    ts REAL NOT NULL, type TEXT NOT NULL, profile TEXT, detail TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS events_idx ON events (type, ts);
CREATE INDEX IF NOT EXISTS events_ts ON events (ts);
"""

RETENTION_S = 60 * 24 * 3600


@dataclass
class Event:
    ts: float
    type: str
    profile: str | None
    detail: dict


def _detail(text):
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


class Store:
    def __init__(self, path=None):
        self.path = path or core.paths().store / "history.db"
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not self.path.exists():
            os.close(os.open(self.path, os.O_CREAT | os.O_WRONLY, 0o600))
        self._lock = threading.Lock()
        self.db = sqlite3.connect(self.path, timeout=10, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript(SCHEMA)

    def close(self):
        self.db.close()

    def _write(self, sql, rows):
        with self._lock, self.db:
            self.db.executemany(sql, rows)

    def add_samples(self, ts, profile, limits):
        self._write("INSERT INTO samples VALUES (?, ?, ?, ?, ?)", [
            (ts, profile, lim.kind, lim.percent,
             lim.resets_at.timestamp() if lim.resets_at else None)
            for lim in limits])

    def samples(self, profile, kind, since):
        with self._lock:
            return self.db.execute(
                "SELECT ts, percent, resets_at FROM samples "
                "WHERE profile = ? AND kind = ? AND ts >= ? ORDER BY ts",
                (profile, kind, since)).fetchall()

    def add_event(self, ts, type, profile, detail):
        self._log_switch(ts, type, profile, detail)
        self._write("INSERT INTO events VALUES (?, ?, ?, ?)",
                    [(ts, type, profile, json.dumps(detail))])

    def _log_switch(self, ts, type, profile, detail):
        """Bascules et échecs de bascule : recopiés dans le journal commun des actions."""
        if type not in ("switch", "error") or not isinstance(detail, dict):
            return
        mode, op = detail.get("mode"), detail.get("op")
        if (type == "switch" and mode == "initial") or (type == "error" and op not in
                                                        ("auto_switch", "notification", "manual")):
            return
        # un historique ailleurs (tests, copie) a son journal à côté de lui
        usual = self.path == core.paths().store / "history.db"
        source = detail.get("from")
        action_log.record(
            "compte", "bascule", "faite" if type == "switch" else "échec", at=ts,
            name=f"{source} → {profile}" if source else profile,
            detail=detail.get("message") or detail.get("reason") or detail.get("via") or mode,
            path_=None if usual else self.path.parent / "actions.jsonl")

    def events(self, since, type=None, profile=None, types=None):
        """Événements depuis `since` (ordre chronologique), d'un type ou de plusieurs
        (`types`). Un détail illisible devient {}."""
        sql, args = "SELECT ts, type, profile, detail FROM events WHERE ts >= ?", [since]
        if type:
            sql, args = sql + " AND type = ?", args + [type]
        if types:
            types = list(types)
            sql += " AND type IN (" + ", ".join("?" * len(types)) + ")"
            args += types
        if profile:
            sql, args = sql + " AND profile = ?", args + [profile]
        with self._lock:
            rows = self.db.execute(sql + " ORDER BY ts", args).fetchall()
        return [Event(ts, t, p, _detail(d)) for ts, t, p, d in rows]

    def last_event(self, type, profile=None, before=None):
        """Dernier événement de ce type (avant `before` s'il est donné), ou None."""
        sql, args = "SELECT ts, type, profile, detail FROM events WHERE type = ?", [type]
        if profile:
            sql, args = sql + " AND profile = ?", args + [profile]
        if before is not None:
            sql, args = sql + " AND ts < ?", args + [before]
        with self._lock:
            row = self.db.execute(sql + " ORDER BY ts DESC LIMIT 1", args).fetchone()
        return Event(row[0], row[1], row[2], _detail(row[3])) if row else None

    def active_periods(self, since, until):
        """Périodes (début, fin, profil) d'après les événements de bascule."""
        with self._lock:
            before = self.db.execute(
                "SELECT ts, profile FROM events WHERE type = 'switch' AND ts <= ? "
                "ORDER BY ts DESC LIMIT 1", (since,)).fetchone()
            after = self.db.execute(
                "SELECT ts, profile FROM events WHERE type = 'switch' AND ts > ? AND ts < ? "
                "ORDER BY ts", (since, until)).fetchall()
        points = ([(since, before[1])] if before else []) + list(after)
        out = []
        for i, (start, profile) in enumerate(points):
            end = points[i + 1][0] if i + 1 < len(points) else until
            if end > start:
                out.append((start, end, profile))
        return out

    def prune(self, before):
        with self._lock, self.db:
            self.db.execute("DELETE FROM samples WHERE ts < ?", (before,))
            self.db.execute("DELETE FROM events WHERE ts < ?", (before,))
