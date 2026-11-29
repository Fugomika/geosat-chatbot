"""Penyimpanan milik bot (SQLite): konteks 15 menit, log 30 hari, batas permintaan, dedup pesan.

Akun GEOSAT baca-saja, jadi data yang ditulis bot disimpan terpisah di sini (SRS 6.2).
"""
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from typing import Any, Optional

from app.config import get_settings
from app.utils import mask_number

SCHEMA = """
CREATE TABLE IF NOT EXISTS chat_contexts (
    phone TEXT PRIMARY KEY,
    last_mobile_id INTEGER,
    pending_intent TEXT,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS request_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at REAL NOT NULL,
    phone_masked TEXT NOT NULL,
    intent TEXT,
    ship_name TEXT,
    status TEXT NOT NULL,
    duration_ms INTEGER,
    llm_called INTEGER NOT NULL DEFAULT 0,
    db_called INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_logs_created ON request_logs (created_at);
CREATE TABLE IF NOT EXISTS rate_events (
    phone TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_rate_phone ON rate_events (phone, created_at);
CREATE TABLE IF NOT EXISTS telegram_links (
    chat_id INTEGER PRIMARY KEY,
    phone TEXT NOT NULL,
    linked_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS processed_messages (
    message_id TEXT PRIMARY KEY,
    created_at REAL NOT NULL
);
"""


def _connect() -> sqlite3.Connection:
    path = get_settings().BOT_DB_PATH
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5)
    conn.row_factory = sqlite3.Row
    return conn


def init() -> None:
    with closing(_connect()) as conn, conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)


def mark_processed(message_id: str) -> bool:
    """False bila pesan sudah pernah diproses (Meta mengirim ulang webhook yang lambat dibalas)."""
    with closing(_connect()) as conn, conn:
        cur = conn.execute(
            "INSERT OR IGNORE INTO processed_messages (message_id, created_at) VALUES (?, ?)",
            (message_id, time.time()),
        )
        return cur.rowcount == 1


def link_telegram(chat_id: int, phone: str) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute(
            "INSERT INTO telegram_links (chat_id, phone, linked_at) VALUES (?, ?, ?) "
            "ON CONFLICT(chat_id) DO UPDATE SET phone = excluded.phone, linked_at = excluded.linked_at",
            (chat_id, phone, time.time()),
        )


def telegram_phone(chat_id: int) -> Optional[str]:
    with closing(_connect()) as conn:
        row = conn.execute("SELECT phone FROM telegram_links WHERE chat_id = ?", (chat_id,)).fetchone()
    return row["phone"] if row else None


def hit_rate_limit(phone: str) -> bool:
    """Catat pesan lalu cek apakah nomor ini melewati batas (SRS-FR-25)."""
    s = get_settings()
    now = time.time()
    window_start = now - s.RATE_LIMIT_WINDOW_MINUTES * 60
    with closing(_connect()) as conn, conn:
        conn.execute("INSERT INTO rate_events (phone, created_at) VALUES (?, ?)", (phone, now))
        (count,) = conn.execute(
            "SELECT COUNT(*) FROM rate_events WHERE phone = ? AND created_at >= ?", (phone, window_start)
        ).fetchone()
    return count > s.RATE_LIMIT_MAX


def get_context(phone: str) -> Optional[dict[str, Any]]:
    ttl = get_settings().CONTEXT_TTL_MINUTES * 60
    with closing(_connect()) as conn:
        row = conn.execute(
            "SELECT last_mobile_id, pending_intent FROM chat_contexts WHERE phone = ? AND updated_at >= ?",
            (phone, time.time() - ttl),
        ).fetchone()
    return dict(row) if row else None


def save_context(phone: str, last_mobile_id: Optional[int], pending_intent: Optional[str]) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute(
            """
            INSERT INTO chat_contexts (phone, last_mobile_id, pending_intent, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(phone) DO UPDATE SET
                last_mobile_id = excluded.last_mobile_id,
                pending_intent = excluded.pending_intent,
                updated_at = excluded.updated_at
            """,
            (phone, last_mobile_id, pending_intent, time.time()),
        )


def save_log(
    phone: str,
    status: str,
    duration_ms: int,
    intent: Optional[str] = None,
    ship_name: Optional[str] = None,
    llm_called: bool = False,
    db_called: bool = False,
) -> None:
    """Isi pesan tidak disimpan; hanya kolom yang disebut SRS-FR-24."""
    with closing(_connect()) as conn, conn:
        conn.execute(
            """
            INSERT INTO request_logs
                (created_at, phone_masked, intent, ship_name, status, duration_ms, llm_called, db_called)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (time.time(), mask_number(phone), intent, ship_name, status, duration_ms,
             int(llm_called), int(db_called)),
        )


def purge_expired() -> None:
    """Hapus log > 30 hari (SRS-NFR-08) dan data sementara yang sudah tidak terpakai."""
    s = get_settings()
    now = time.time()
    with closing(_connect()) as conn, conn:
        conn.execute("DELETE FROM request_logs WHERE created_at < ?", (now - s.LOG_RETENTION_DAYS * 86400,))
        conn.execute("DELETE FROM rate_events WHERE created_at < ?", (now - s.RATE_LIMIT_WINDOW_MINUTES * 60,))
        conn.execute("DELETE FROM chat_contexts WHERE updated_at < ?", (now - s.CONTEXT_TTL_MINUTES * 60,))
        conn.execute("DELETE FROM processed_messages WHERE created_at < ?", (now - 86400,))
