"""Shared and durable request budget for a single temporary public link."""
from contextlib import closing
import hashlib
import sqlite3

from . import deepseek

MAX_CALLS = 20
MAX_OUTPUT = 400


class VisitorTeacher:
    def __init__(self, key, path, hostname):
        self._key = key
        self.path = path
        self.share = hashlib.sha256(hostname.lower().encode()).hexdigest()
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS quota(link TEXT PRIMARY KEY, used INTEGER NOT NULL)")
            db.execute("INSERT OR IGNORE INTO quota VALUES (?,0)", (self.share,))

    def remaining(self):
        with closing(sqlite3.connect(self.path)) as db:
            used = db.execute("SELECT used FROM quota WHERE link=?", (self.share,)).fetchone()[0]
        return max(0, MAX_CALLS - used)

    def __call__(self, messages):
        # Charge an attempt before any network I/O. A timeout may still have been billed.
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            claimed = db.execute("UPDATE quota SET used=used+1 WHERE link=? AND used<?",
                                 (self.share, MAX_CALLS)).rowcount
        if not claimed:
            return None
        # Keep the system evidence and at most the last two exchanges plus the question.
        recent = messages[1:][-5:]
        bounded = [{"role": m["role"], "content": m["content"][:800]} for m in recent]
        return deepseek.complete(self._key, [messages[0], *bounded], limit=MAX_OUTPUT)[0]
