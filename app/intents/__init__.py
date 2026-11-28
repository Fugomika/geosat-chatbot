"""Satu modul per intent (SRS-NFR-10). Intent baru cukup ditambahkan ke HANDLERS dan ke TOOLS di llm_service."""
from app.intents import position, sensor, weather

HANDLERS = {
    "position": position.build_reply,
    "weather": weather.build_reply,
    "sensor": sensor.build_reply,
}

MENU_NUMBERS = {"1": "position", "2": "weather", "3": "sensor"}
