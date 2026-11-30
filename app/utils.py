"""Format pesan (SRS 3.1), samaran nomor (SRS-NFR-08), dan verifikasi webhook (SRS-FR-01)."""
import hashlib
import hmac
import re
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from typing import Optional, Union

WIB = timezone(timedelta(hours=7), name="WIB")

MONTHS_ID = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]

COMPASS_ID = [
    "Utara", "Timur Laut", "Timur", "Tenggara",
    "Selatan", "Barat Daya", "Barat", "Barat Laut",
]

Number = Union[int, float, Decimal, str]


def to_wib(dt: datetime) -> datetime:
    """Datetime naive dianggap sudah WIB (kolom *_wib pada view GEOSAT)."""
    return dt.replace(tzinfo=WIB) if dt.tzinfo is None else dt.astimezone(WIB)


def format_date_wib(dt: datetime) -> str:
    d = to_wib(dt)
    return f"{d.day:02d} {MONTHS_ID[d.month - 1]} {d.year} {d.hour:02d}:{d.minute:02d} WIB"


def format_age(dt: datetime) -> str:
    minutes = max(0, int((datetime.now(WIB) - to_wib(dt)).total_seconds() // 60))
    if minutes < 60:
        return f"{minutes} menit lalu"
    if minutes < 48 * 60:
        return f"{minutes // 60} jam lalu"
    return f"{minutes // (24 * 60)} hari lalu"


def format_number_id(value: Number, digits: int = 0) -> str:
    """1250 -> '1.250', 12.6 -> '12,6' (pemisah ribuan titik, desimal koma)."""
    q = Decimal(str(value)).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    text = f"{q:,.{digits}f}"
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def format_coord(value: Number) -> str:
    return f"{float(value):.5f}"


def compass_id(degrees: Number) -> str:
    return COMPASS_ID[round(float(degrees) % 360 / 45) % 8]


def normalize_phone(raw: str) -> str:
    """Format 62xxxxxxxxxx (SRS-FR-04), sama dengan aturan view bot_accounts."""
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("0"):
        return "62" + digits[1:]
    if digits.startswith("8"):
        return "62" + digits
    return digits


def mask_number(phone: str) -> str:
    """6281234567890 -> 6281******890."""
    phone = phone or ""
    if len(phone) <= 7:
        return "******"
    return f"{phone[:4]}******{phone[-3:]}"


def verify_webhook_signature(body: bytes, signature_header: Optional[str], app_secret: str) -> bool:
    if not signature_header or not app_secret:
        return False
    expected = "sha256=" + hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header)
