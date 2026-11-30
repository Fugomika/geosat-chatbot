"""UC-03: posisi kapal (SRS-FR-12, SRS-FR-13)."""
from datetime import datetime, timedelta
from typing import Any

from app.config import get_settings
from app.utils import WIB, compass_id, format_age, format_coord, format_date_wib, format_number_id, to_wib


async def build_reply(vessel: dict[str, Any]) -> str:
    name = vessel["name"]
    if vessel.get("lat") is None or vessel.get("lon") is None or vessel.get("reported_at_wib") is None:
        return f"Maaf, posisi {name} belum tersedia."

    lat, lon = format_coord(vessel["lat"]), format_coord(vessel["lon"])
    speed = format_number_id(vessel["speed_knot"], 1) if vessel.get("speed_knot") is not None else "-"
    heading = vessel.get("heading")
    heading_text = f"{int(round(float(heading)))}° ({compass_id(heading)})" if heading is not None else "-"

    lines = [
        f"*Posisi {name}*",
        f"Koordinat: {lat}, {lon}",
        f"Kecepatan: {speed} knot | Haluan: {heading_text}",
        f"Laporan terakhir: {format_date_wib(vessel['reported_at_wib'])}",
        f"Peta: https://maps.google.com/?q={lat},{lon}",
    ]
    if is_stale(vessel["reported_at_wib"]):
        lines.append(f"Catatan: laporan terakhir diterima {format_age(vessel['reported_at_wib'])}, "
                     "posisi saat ini bisa berbeda.")
    return "\n".join(lines)


def is_stale(reported_at: datetime) -> bool:
    max_age = timedelta(hours=get_settings().STALE_POSITION_HOURS)
    return datetime.now(WIB) - to_wib(reported_at) > max_age
