"""Stockage local (SQLite) : réglages du serveur, galeries, collections, avertissements.

Aucune dépendance externe : sqlite3 est dans la bibliothèque standard.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS guild_settings (
    guild_id        INTEGER PRIMARY KEY,
    log_channel     INTEGER,
    gallery_channel INTEGER,
    drop_channel    INTEGER,
    welcome_channel INTEGER,
    rules_channel   INTEGER,
    member_role     INTEGER,
    staff_role      INTEGER,
    announce_role   INTEGER,
    submission_channel INTEGER,
    roles_channel   INTEGER,
    drop_hour       INTEGER DEFAULT 10,
    last_drop       TEXT,
    last_drop_key   TEXT,
    build_version   INTEGER DEFAULT 0,
    created_at      TEXT
);

CREATE TABLE IF NOT EXISTS gallery_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id    INTEGER NOT NULL,
    channel_id  INTEGER NOT NULL,
    message_id  INTEGER,
    title       TEXT,
    seed_key    TEXT,
    variant     INTEGER DEFAULT 0,
    author_id   INTEGER,
    source      TEXT DEFAULT 'seed',
    created_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_items_guild ON gallery_items(guild_id);

CREATE TABLE IF NOT EXISTS collections (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id   INTEGER NOT NULL,
    user_id    INTEGER NOT NULL,
    url        TEXT NOT NULL,
    title      TEXT,
    note       TEXT,
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_col_guild_user ON collections(guild_id, user_id);

CREATE TABLE IF NOT EXISTS submissions (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id   INTEGER NOT NULL,
    user_id    INTEGER NOT NULL,
    thread_id  INTEGER,
    message_id INTEGER,
    status     TEXT DEFAULT 'pending',
    url        TEXT,
    note       TEXT,
    created_at TEXT
);

CREATE TABLE IF NOT EXISTS warnings (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    guild_id     INTEGER NOT NULL,
    user_id      INTEGER NOT NULL,
    moderator_id INTEGER,
    reason       TEXT,
    created_at   TEXT
);

CREATE TABLE IF NOT EXISTS birthdays (
    guild_id  INTEGER NOT NULL,
    user_id   INTEGER NOT NULL,
    day       INTEGER NOT NULL,
    month     INTEGER NOT NULL,
    added_at  TEXT,
    PRIMARY KEY (guild_id, user_id)
);

CREATE TABLE IF NOT EXISTS counters (
    guild_id INTEGER NOT NULL,
    key      TEXT NOT NULL,
    value    INTEGER DEFAULT 0,
    PRIMARY KEY (guild_id, key)
);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        with self._conn() as conn:
            conn.executescript(SCHEMA)
            self._migrate(conn)

    @staticmethod
    def _migrate(conn: sqlite3.Connection) -> None:
        """Ajoute les colonnes manquantes sur une base existante."""
        cols = {row[1] for row in conn.execute("PRAGMA table_info(guild_settings)")}
        for name, ddl in (
            ("submission_channel", "INTEGER"),
            ("roles_channel", "INTEGER"),
            ("last_drop_key", "TEXT"),
            ("build_version", "INTEGER DEFAULT 0"),
        ):
            if name not in cols:
                conn.execute(f"ALTER TABLE guild_settings ADD COLUMN {name} {ddl}")

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    # ── helpers ──────────────────────────────────────────────────────────
    def execute(self, sql: str, params: Iterable[Any] = ()) -> None:
        with self._lock, self._conn() as conn:
            conn.execute(sql, tuple(params))

    def query(self, sql: str, params: Iterable[Any] = ()) -> list[sqlite3.Row]:
        with self._lock, self._conn() as conn:
            return list(conn.execute(sql, tuple(params)))

    def scalar(self, sql: str, params: Iterable[Any] = (), default: Any = None) -> Any:
        rows = self.query(sql, params)
        return rows[0][0] if rows else default

    # ── réglages ─────────────────────────────────────────────────────────
    def ensure_guild(self, guild_id: int) -> sqlite3.Row:
        row = self.get_guild(guild_id)
        if row is None:
            self.execute(
                "INSERT OR IGNORE INTO guild_settings (guild_id, created_at) VALUES (?, ?)",
                (guild_id, utcnow()),
            )
            row = self.get_guild(guild_id)
        return row  # type: ignore[return-value]

    def get_guild(self, guild_id: int) -> Optional[sqlite3.Row]:
        rows = self.query("SELECT * FROM guild_settings WHERE guild_id = ?", (guild_id,))
        return rows[0] if rows else None

    def set_setting(self, guild_id: int, **kwargs: Any) -> None:
        self.ensure_guild(guild_id)
        if not kwargs:
            return
        cols = ", ".join(f"{k} = ?" for k in kwargs)
        self.execute(
            f"UPDATE guild_settings SET {cols} WHERE guild_id = ?",
            (*kwargs.values(), guild_id),
        )

    # ── galerie ──────────────────────────────────────────────────────────
    def add_item(
        self,
        guild_id: int,
        channel_id: int,
        message_id: int,
        title: str,
        seed_key: str = "",
        variant: int = 0,
        author_id: Optional[int] = None,
        source: str = "seed",
    ) -> int:
        with self._lock, self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO gallery_items (guild_id, channel_id, message_id, title, seed_key, variant, author_id, source, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (guild_id, channel_id, message_id, title, seed_key, variant, author_id, source, utcnow()),
            )
            return int(cur.lastrowid or 0)

    def count_items(self, guild_id: int, channel_id: Optional[int] = None) -> int:
        if channel_id:
            return int(
                self.scalar(
                    "SELECT COUNT(*) FROM gallery_items WHERE guild_id = ? AND channel_id = ?",
                    (guild_id, channel_id),
                    0,
                )
            )
        return int(self.scalar("SELECT COUNT(*) FROM gallery_items WHERE guild_id = ?", (guild_id,), 0))

    def items_for_channel(self, guild_id: int, channel_id: int, limit: int = 60) -> list[sqlite3.Row]:
        return self.query(
            "SELECT * FROM gallery_items WHERE guild_id = ? AND channel_id = ? ORDER BY id DESC LIMIT ?",
            (guild_id, channel_id, limit),
        )

    def random_item(self, guild_id: int, channel_id: Optional[int] = None) -> Optional[sqlite3.Row]:
        if channel_id:
            rows = self.query(
                "SELECT * FROM gallery_items WHERE guild_id = ? AND channel_id = ? ORDER BY RANDOM() LIMIT 1",
                (guild_id, channel_id),
            )
        else:
            rows = self.query(
                "SELECT * FROM gallery_items WHERE guild_id = ? ORDER BY RANDOM() LIMIT 1", (guild_id,)
            )
        return rows[0] if rows else None

    # ── collections ──────────────────────────────────────────────────────
    def add_collection(self, guild_id: int, user_id: int, url: str, title: str = "", note: str = "") -> int:
        with self._lock, self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO collections (guild_id, user_id, url, title, note, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (guild_id, user_id, url, title, note, utcnow()),
            )
            return int(cur.lastrowid or 0)

    def collection(self, guild_id: int, user_id: int, limit: int = 50) -> list[sqlite3.Row]:
        return self.query(
            "SELECT * FROM collections WHERE guild_id = ? AND user_id = ? ORDER BY id DESC LIMIT ?",
            (guild_id, user_id, limit),
        )

    def count_collection(self, guild_id: int, user_id: int) -> int:
        return int(
            self.scalar(
                "SELECT COUNT(*) FROM collections WHERE guild_id = ? AND user_id = ?",
                (guild_id, user_id),
                0,
            )
        )

    def remove_collection(self, guild_id: int, user_id: int, item_id: int) -> bool:
        with self._lock, self._conn() as conn:
            cur = conn.execute(
                "DELETE FROM collections WHERE id = ? AND guild_id = ? AND user_id = ?",
                (item_id, guild_id, user_id),
            )
            return cur.rowcount > 0

    # ── soumissions ──────────────────────────────────────────────────────
    def add_submission(
        self,
        guild_id: int,
        user_id: int,
        thread_id: Optional[int] = None,
        message_id: Optional[int] = None,
        note: str = "",
    ) -> int:
        with self._lock, self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO submissions (guild_id, user_id, thread_id, message_id, note, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (guild_id, user_id, thread_id, message_id, note, utcnow()),
            )
            return int(cur.lastrowid or 0)

    def set_submission_status(self, thread_id: int, status: str, url: str = "") -> None:
        self.execute(
            "UPDATE submissions SET status = ?, url = ? WHERE thread_id = ?",
            (status, url, thread_id),
        )

    def pending_submissions(self, guild_id: int, limit: int = 10) -> list[sqlite3.Row]:
        return self.query(
            "SELECT * FROM submissions WHERE guild_id = ? AND status = 'pending' ORDER BY id DESC LIMIT ?",
            (guild_id, limit),
        )

    def count_submissions(self, guild_id: int, status: Optional[str] = None) -> int:
        if status:
            return int(
                self.scalar(
                    "SELECT COUNT(*) FROM submissions WHERE guild_id = ? AND status = ?",
                    (guild_id, status),
                    0,
                )
            )
        return int(self.scalar("SELECT COUNT(*) FROM submissions WHERE guild_id = ?", (guild_id,), 0))

    # ── avertissements ───────────────────────────────────────────────────
    def add_warning(self, guild_id: int, user_id: int, moderator_id: int, reason: str) -> int:
        with self._lock, self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO warnings (guild_id, user_id, moderator_id, reason, created_at) VALUES (?, ?, ?, ?, ?)",
                (guild_id, user_id, moderator_id, reason, utcnow()),
            )
            return int(cur.lastrowid or 0)

    def warnings_for(self, guild_id: int, user_id: int) -> list[sqlite3.Row]:
        return self.query(
            "SELECT * FROM warnings WHERE guild_id = ? AND user_id = ? ORDER BY id DESC",
            (guild_id, user_id),
        )

    def clear_warnings(self, guild_id: int, user_id: int) -> int:
        with self._lock, self._conn() as conn:
            cur = conn.execute(
                "DELETE FROM warnings WHERE guild_id = ? AND user_id = ?", (guild_id, user_id)
            )
            return cur.rowcount

    # ── anniversaires ────────────────────────────────────────────────────
    def set_birthday(self, guild_id: int, user_id: int, day: int, month: int) -> None:
        self.execute(
            "INSERT OR REPLACE INTO birthdays (guild_id, user_id, day, month, added_at) VALUES (?, ?, ?, ?, ?)",
            (guild_id, user_id, day, month, utcnow()),
        )

    def birthdays_on(self, guild_id: int, day: int, month: int) -> list[sqlite3.Row]:
        return self.query(
            "SELECT * FROM birthdays WHERE guild_id = ? AND day = ? AND month = ?",
            (guild_id, day, month),
        )

    def remove_birthday(self, guild_id: int, user_id: int) -> None:
        self.execute(
            "DELETE FROM birthdays WHERE guild_id = ? AND user_id = ?", (guild_id, user_id)
        )

    # ── divers ───────────────────────────────────────────────────────────
    def bump_counter(self, guild_id: int, key: str, amount: int = 1) -> int:
        with self._lock, self._conn() as conn:
            conn.execute(
                "INSERT INTO counters (guild_id, key, value) VALUES (?, ?, ?)"
                " ON CONFLICT(guild_id, key) DO UPDATE SET value = value + ?",
                (guild_id, key, amount, amount),
            )
            row = conn.execute(
                "SELECT value FROM counters WHERE guild_id = ? AND key = ?", (guild_id, key)
            ).fetchone()
            return int(row[0]) if row else 0

    def get_counter(self, guild_id: int, key: str) -> int:
        return int(
            self.scalar(
                "SELECT value FROM counters WHERE guild_id = ? AND key = ?", (guild_id, key), 0
            )
        )

    def set_meta(self, key: str, value: str) -> None:
        self.execute(
            "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, value)
        )

    def get_meta(self, key: str, default: str = "") -> str:
        return str(self.scalar("SELECT value FROM meta WHERE key = ?", (key,), default))

    def reset_guild(self, guild_id: int) -> None:
        for table in ("gallery_items", "collections", "submissions", "warnings", "birthdays", "counters"):
            self.execute(f"DELETE FROM {table} WHERE guild_id = ?", (guild_id,))
        self.execute("DELETE FROM guild_settings WHERE guild_id = ?", (guild_id,))
