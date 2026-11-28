"""UC-04: cuaca di sekitar kapal dari Open-Meteo (SRS-FR-14..16)."""
import asyncio
import logging
from datetime import datetime
from typing import Any, Optional

import httpx

from app.config import get_settings
from app.utils import compass_id, format_number_id

logger = logging.getLogger(__name__)

WMO_CODES = {
    0: "Cerah", 1: "Cerah berawan", 2: "Berawan sebagian", 3: "Berawan",
    45: "Berkabut", 48: "Berkabut",
    51: "Gerimis ringan", 53: "Gerimis", 55: "Gerimis lebat",
    56: "Gerimis ringan", 57: "Gerimis",
    61: "Hujan ringan", 63: "Hujan sedang", 65: "Hujan lebat",
    66: "Hujan ringan", 67: "Hujan lebat",
    80: "Hujan lokal ringan", 81: "Hujan lokal", 82: "Hujan lokal lebat",
    95: "Badai petir", 96: "Badai petir disertai hujan es", 99: "Badai petir disertai hujan es",
}


class WeatherUnavailable(Exception):
    pass


async def build_reply(vessel: dict[str, Any]) -> str:
    name = vessel["name"]
    if vessel.get("lat") is None or vessel.get("lon") is None:
        return f"Maaf, posisi {name} belum tersedia sehingga cuaca belum dapat ditentukan."

    lat, lon = float(vessel["lat"]), float(vessel["lon"])
    async with httpx.AsyncClient(timeout=get_settings().EXTERNAL_TIMEOUT_SECONDS) as client:
        forecast, wave = await asyncio.gather(_forecast(client, lat, lon), _wave_height(client, lat, lon))

    lines = [
        f"*Cuaca di sekitar {name}*",
        f"Kondisi: {WMO_CODES.get(int(forecast['weather_code']), 'Tidak diketahui')}",
        f"Suhu udara: {format_number_id(forecast['temperature_2m'])} °C",
        f"Angin: {format_number_id(forecast['wind_speed_10m'])} km/jam "
        f"dari {compass_id(forecast['wind_direction_10m'])}",
    ]
    if wave is not None:
        lines.append(f"Tinggi gelombang: {format_number_id(wave, 1)} m")
    data_time = datetime.fromisoformat(forecast["time"])
    lines.append(f"Sumber: Open-Meteo, {data_time:%H:%M} WIB (prakiraan, bukan pengukuran di kapal)")
    return "\n".join(lines)


async def _forecast(client: httpx.AsyncClient, lat: float, lon: float) -> dict[str, Any]:
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "weather_code,temperature_2m,wind_speed_10m,wind_direction_10m",
        "timezone": "Asia/Jakarta",
    }
    try:
        resp = await client.get(get_settings().OPEN_METEO_URL, params=params)
        resp.raise_for_status()
        return resp.json()["current"]
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        raise WeatherUnavailable(str(exc)) from exc


async def _wave_height(client: httpx.AsyncClient, lat: float, lon: float) -> Optional[float]:
    """Opsional (SRS-FR-15): titik di darat atau API gagal berarti baris gelombang tidak ditampilkan."""
    params = {"latitude": lat, "longitude": lon, "current": "wave_height", "timezone": "Asia/Jakarta"}
    try:
        resp = await client.get(get_settings().OPEN_METEO_MARINE_URL, params=params)
        resp.raise_for_status()
        return resp.json()["current"]["wave_height"]
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        logger.info("Tinggi gelombang tidak tersedia: %s", exc)
        return None
