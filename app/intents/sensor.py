"""UC-05: data sensor terakhir (SRS-FR-17, SRS-FR-18). Hanya sensor yang bernilai yang ditampilkan."""
import asyncio
from typing import Any

from app import geosat
from app.intents.position import is_stale
from app.utils import format_age, format_date_wib, format_number_id

VOLTAGE_SOURCE_LABEL = {"eksternal": "sumber eksternal", "internal": "sumber internal"}

# Bagian yang ditanya ditaruh paling atas; sisanya tetap ditampilkan di bawahnya.
FOCUS_WORDS = {
    "fuel": ("bbm", "solar", "bahan bakar", "bensin"),
    "rpm": ("rpm", "putaran"),
    "temp": ("suhu", "panas", "temperatur"),
    "power": ("tegangan", "volt", "aki", "baterai", "arus"),
}


async def build_reply(vessel: dict[str, Any], question: str = "") -> str:
    name = vessel["name"]
    unavailable = f"Maaf, data sensor tidak tersedia untuk {name}."
    if not vessel.get("has_sensor"):
        return unavailable
    log = await asyncio.to_thread(geosat.latest_sensor, vessel["mobile_id"])
    if not log:
        return unavailable

    parts = _parts(vessel, log)
    if not parts:
        return unavailable

    received = log["received_at_wib"]
    when = f"{format_date_wib(received)} ({format_age(received)})"
    focus = next((k for k, words in FOCUS_WORDS.items() if k in parts and any(w in question.lower() for w in words)),
                 None)
    if focus:
        lines = [f"*{parts.pop(focus)}* pada {name}", f"Waktu data: {when}"]
        if parts:
            lines += ["", "Data sensor lainnya:", *parts.values()]
    else:
        lines = [f"*Data sensor {name}*", f"Waktu data: {when}", *parts.values()]
    if is_stale(received):
        lines.append("Catatan: data sensor ini sudah lama tidak diperbarui, kondisi saat ini bisa berbeda.")
    return "\n".join(lines)


def _parts(vessel: dict[str, Any], log: dict[str, Any]) -> dict[str, str]:
    parts = {}
    rpm = [
        f"RPM mesin {i}: {format_number_id(log[key])}"
        for i, key in ((1, "rpm1"), (2, "rpm2"))
        if log.get(key) is not None
    ]
    if rpm:
        parts["rpm"] = " | ".join(rpm)

    if log.get("fuel_volume_l") is not None:
        fuel = f"BBM: {format_number_id(log['fuel_volume_l'])} L"
        capacity = vessel.get("fuel_tank_capacity_l")
        if capacity:
            percent = round(float(log["fuel_volume_l"]) / float(capacity) * 100)
            fuel += f" dari kapasitas {format_number_id(capacity)} L (sekitar {percent}%)"
        parts["fuel"] = fuel

    temps = []
    if log.get("ambient_temp") is not None:
        temps.append(f"Suhu ruang mesin: {format_number_id(log['ambient_temp'])} °C")
    if log.get("box_temp") is not None:
        temps.append(f"Suhu perangkat: {format_number_id(log['box_temp'])} °C")
    if temps:
        parts["temp"] = " | ".join(temps)

    power = []
    if log.get("voltage_v") is not None:
        volt = f"Tegangan: {format_number_id(log['voltage_v'], 1)} V"
        source = VOLTAGE_SOURCE_LABEL.get(log.get("voltage_source") or "")
        power.append(f"{volt} ({source})" if source else volt)
    if log.get("current_a") is not None:
        power.append(f"Arus: {format_number_id(log['current_a'], 1)} A")
    if power:
        parts["power"] = " | ".join(power)
    return parts
