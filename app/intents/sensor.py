"""UC-05: data sensor terakhir (SRS-FR-17, SRS-FR-18). Hanya sensor yang bernilai yang ditampilkan."""
import asyncio
from typing import Any

from app import geosat
from app.utils import format_date_wib, format_number_id

VOLTAGE_SOURCE_LABEL = {"eksternal": "sumber eksternal", "internal": "sumber internal"}


async def build_reply(vessel: dict[str, Any]) -> str:
    name = vessel["name"]
    unavailable = f"Maaf, data sensor tidak tersedia untuk {name}."
    if not vessel.get("has_sensor"):
        return unavailable
    log = await asyncio.to_thread(geosat.latest_sensor, vessel["mobile_id"])
    if not log:
        return unavailable

    lines = [f"*Data sensor {name}*", f"Waktu data: {format_date_wib(log['received_at_wib'])}"]

    rpm = [
        f"RPM mesin {i}: {format_number_id(log[key])}"
        for i, key in ((1, "rpm1"), (2, "rpm2"))
        if log.get(key) is not None
    ]
    if rpm:
        lines.append(" | ".join(rpm))

    if log.get("fuel_volume_l") is not None:
        fuel = f"BBM: {format_number_id(log['fuel_volume_l'])} L"
        if vessel.get("fuel_tank_capacity_l"):
            fuel += f" dari kapasitas {format_number_id(vessel['fuel_tank_capacity_l'])} L"
        lines.append(fuel)

    temps = []
    if log.get("ambient_temp") is not None:
        temps.append(f"Suhu ruang mesin: {format_number_id(log['ambient_temp'])} °C")
    if log.get("box_temp") is not None:
        temps.append(f"Suhu perangkat: {format_number_id(log['box_temp'])} °C")
    if temps:
        lines.append(" | ".join(temps))

    power = []
    if log.get("voltage_v") is not None:
        volt = f"Tegangan: {format_number_id(log['voltage_v'], 1)} V"
        source = VOLTAGE_SOURCE_LABEL.get(log.get("voltage_source") or "")
        power.append(f"{volt} ({source})" if source else volt)
    if log.get("current_a") is not None:
        power.append(f"Arus: {format_number_id(log['current_a'], 1)} A")
    if power:
        lines.append(" | ".join(power))

    if len(lines) == 2:
        return unavailable
    return "\n".join(lines)
