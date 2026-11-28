import os
from datetime import datetime, timedelta

import pytest

os.environ.update(
    GEOSAT_DB_PASSWORD="test",
    WA_TOKEN="test",
    WA_PHONE_NUMBER_ID="123",
    WA_VERIFY_TOKEN="verify-me",
    WA_APP_SECRET="app-secret",
    LLM_FALLBACK_BASE_URL="",
)

from app import geosat, main, store, whatsapp  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.utils import WIB  # noqa: E402

OWNER = "6281234567890"
SINGLE = "6281111111111"
STRANGER = "6289999999999"


def _now() -> datetime:
    return datetime.now(WIB).replace(tzinfo=None)


def _vessel(mobile_id, name, lat, lon, minutes_ago, has_sensor, capacity=None, speed=7.5, heading=85):
    return {
        "mobile_id": mobile_id, "name": name, "lat": lat, "lon": lon, "speed_knot": speed, "heading": heading,
        "reported_at_wib": _now() - timedelta(minutes=minutes_ago), "has_sensor": has_sensor,
        "fuel_tank_capacity_l": capacity,
    }


@pytest.fixture
def fake_geosat(monkeypatch):
    """Data sama dengan dev/mock_bot_views.sql, tanpa MySQL."""
    accounts = {OWNER: [1, 2], SINGLE: [3]}
    vessels = {
        1: [
            _vessel(101, "KM Bahari Jaya", -6.05234, 106.81234, 20, 1, 1500),
            _vessel(102, "KM Samudra Indah", -5.9812, 106.90455, 35, 1, 2000, speed=0.2, heading=12),
            _vessel(103, "KM Laut Biru", -7.1201, 112.7802, 50, 0),
        ],
        2: [_vessel(104, "KM Nusantara", -5.1302, 119.3801, 60 * 48, 0, speed=0, heading=0)],
        3: [_vessel(201, "KM Mutiara Timur", -8.6501, 115.2102, 15, 1, 1200, speed=5.4, heading=140)],
    }
    sensors = {
        101: {"received_at_wib": _now() - timedelta(minutes=20), "rpm1": 1250, "rpm2": 1240, "fuel_volume_l": 820,
              "ambient_temp": 41, "box_temp": 38, "voltage_v": 12.6, "voltage_source": "eksternal",
              "current_a": 1.2},
        102: {"received_at_wib": _now() - timedelta(minutes=35), "rpm1": 900, "rpm2": None, "fuel_volume_l": 1430,
              "ambient_temp": None, "box_temp": 36, "voltage_v": 3.9, "voltage_source": "internal",
              "current_a": None},
    }
    calls = {"db": 0}

    def find_member_ids(phone):
        calls["db"] += 1
        return accounts.get(phone, [])

    def list_vessels(member_ids):
        calls["db"] += 1
        return sorted([v for m in member_ids for v in vessels[m]], key=lambda v: v["name"])

    def latest_sensor(mobile_id):
        calls["db"] += 1
        return sensors.get(mobile_id)

    monkeypatch.setattr(geosat, "find_member_ids", find_member_ids)
    monkeypatch.setattr(geosat, "list_vessels", list_vessels)
    monkeypatch.setattr(geosat, "latest_sensor", latest_sensor)
    return calls


@pytest.fixture
def fake_llm(monkeypatch):
    """LLM tiruan: tes menentukan hasil klasifikasi; jumlah panggilan dicatat."""
    state = {"result": {"intent": "unknown", "ship_name": ""}, "calls": 0, "fail": False}

    async def classify(message, ship_names):
        state["calls"] += 1
        if state["fail"]:
            raise main.LLMUnavailable("down")
        return state["result"]

    monkeypatch.setattr(main, "classify", classify)
    return state


@pytest.fixture
def sent(monkeypatch):
    outbox = []

    async def send_text(to_phone, text):
        outbox.append((to_phone, text))
        return True

    monkeypatch.setattr(whatsapp, "send_text", send_text)
    return outbox


@pytest.fixture(autouse=True)
def bot_db(tmp_path, monkeypatch):
    monkeypatch.setenv("BOT_DB_PATH", str(tmp_path / "bot.sqlite3"))
    get_settings.cache_clear()
    store.init()
    yield
    get_settings.cache_clear()
