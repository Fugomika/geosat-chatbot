"""Baca data platform GEOSAT dari view bot_* dengan akun baca-saja (SRS 2.4, SRS-FR-04..07).

Akun chatbot_ro hanya punya SELECT pada bot_accounts, bot_vessels, dan bot_sensor_log.
Kewenangan tetap ditegakkan di sini: setiap query kapal difilter dengan member_id milik pengirim.
"""
import re
from typing import Any, Optional

import pymysql
from pymysql.cursors import DictCursor

from app.config import get_settings

VESSEL_COLUMNS = (
    "mobile_id, name, lat, lon, speed_knot, heading, reported_at_wib, has_sensor, fuel_tank_capacity_l"
)


class GeosatUnavailable(Exception):
    pass


def _connect() -> pymysql.connections.Connection:
    s = get_settings()
    timeout = int(s.EXTERNAL_TIMEOUT_SECONDS)
    try:
        return pymysql.connect(
            host=s.GEOSAT_DB_HOST,
            port=s.GEOSAT_DB_PORT,
            user=s.GEOSAT_DB_USER,
            password=s.GEOSAT_DB_PASSWORD,
            database=s.GEOSAT_DB_NAME,
            charset="utf8mb4",
            cursorclass=DictCursor,
            connect_timeout=timeout,
            read_timeout=timeout,
        )
    except pymysql.MySQLError as exc:
        raise GeosatUnavailable(str(exc)) from exc


def _query(sql: str, params: tuple) -> list[dict[str, Any]]:
    conn = _connect()
    try:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            return list(cur.fetchall())
    except pymysql.MySQLError as exc:
        raise GeosatUnavailable(str(exc)) from exc
    finally:
        conn.close()


def find_member_ids(phone: str) -> list[int]:
    """Satu nomor bisa tercatat di beberapa akun; semua member_id diambil."""
    rows = _query("SELECT member_id FROM bot_accounts WHERE no_wa = %s", (phone,))
    return [r["member_id"] for r in rows]


def list_vessels(member_ids: list[int]) -> list[dict[str, Any]]:
    """Gabungan kapal dari semua akun, tanpa duplikat, urut nama."""
    if not member_ids:
        return []
    placeholders = ", ".join(["%s"] * len(member_ids))
    rows = _query(
        f"SELECT {VESSEL_COLUMNS} FROM bot_vessels WHERE member_id IN ({placeholders}) ORDER BY name",
        tuple(member_ids),
    )
    unique: dict[int, dict[str, Any]] = {}
    for row in rows:
        unique.setdefault(row["mobile_id"], row)
    return list(unique.values())


def latest_sensor(mobile_id: int) -> Optional[dict[str, Any]]:
    rows = _query(
        """
        SELECT received_at_wib, rpm1, rpm2, fuel_volume_l, ambient_temp, box_temp,
               voltage_v, voltage_source, current_a
        FROM bot_sensor_log
        WHERE mobile_id = %s
        ORDER BY received_at_utc DESC
        LIMIT 1
        """,
        (mobile_id,),
    )
    return rows[0] if rows else None


GENERIC_WORDS = {"kapal", "km", "kmn", "mv", "tb", "kt", "data", "posisi", "lokasi", "cuaca", "sensor", "bbm", "di",
                 "mana", "yang", "saya", "berapa", "cek", "info"}


def _distinctive_words(text: str) -> set[str]:
    return {w for w in re.findall(r"\w+", text) if len(w) >= 3} - GENERIC_WORDS


def normalize_ship_name(name: str) -> str:
    n = re.sub(r"\s+", " ", (name or "").strip().lower())
    return re.sub(r"^(km\.?|k\.m\.|kmn|mv|m\.v\.|tb|kt|kapal)\s+", "", n).strip()


def match_vessel(vessels: list[dict[str, Any]], text: str) -> Optional[dict[str, Any]]:
    """Cocokkan nama tanpa beda huruf besar-kecil dan awalan KM (SRS-FR-09).

    None bila tidak ada atau ambigu. Kapal di luar daftar milik client tidak pernah cocok (SRS-FR-07).
    """
    target = normalize_ship_name(text)
    if not target:
        return None
    full, partial = [], []
    for vessel in vessels:
        name = normalize_ship_name(vessel["name"])
        if not name:
            continue
        if name == target:
            full.append(vessel)
        elif re.search(rf"\b{re.escape(name)}\b", target) or re.search(rf"\b{re.escape(target)}\b", name):
            partial.append(vessel)
    if len(full) == 1:
        return full[0]
    if not full and len(partial) == 1:
        return partial[0]
    if full or partial:
        return None
    # Nama disebut sebagian ("sensor orbit" untuk ORBIT PROTOTYPE): cukup satu kata khas yang cocok, asal tidak ambigu.
    words = _distinctive_words(target)
    by_word = [v for v in vessels if words & _distinctive_words(normalize_ship_name(v["name"]))]
    return by_word[0] if len(by_word) == 1 else None
