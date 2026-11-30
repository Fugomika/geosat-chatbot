"""Kanal demo WhatsApp lewat WAHA (selama akun WhatsApp Business di Meta belum terverifikasi).

WAHA menautkan satu nomor WhatsApp biasa sebagai perangkat tertaut lalu meneruskan pesan masuk
ke bot lewat webhook. Logika bot tetap sama: pesan diubah ke bentuk pesan Cloud API lalu diproses
oleh app.main. Nomor pengirim berasal dari WhatsApp sendiri, jadi tidak perlu langkah tautkan nomor.
"""
import hashlib
import hmac
import logging
from typing import Optional
from urllib.parse import quote

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)


def enabled() -> bool:
    s = get_settings()
    return bool(s.WAHA_URL and s.WAHA_API_KEY and s.WAHA_WEBHOOK_HMAC_KEY)


def verify_hmac(body: bytes, signature: Optional[str]) -> bool:
    if not signature:
        return False
    expected = hmac.new(get_settings().WAHA_WEBHOOK_HMAC_KEY.encode(), body, hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, signature.strip().lower())


async def _request(method: str, path: str, json: Optional[dict] = None) -> Optional[httpx.Response]:
    s = get_settings()
    try:
        async with httpx.AsyncClient(timeout=s.EXTERNAL_TIMEOUT_SECONDS) as client:
            resp = await client.request(
                method, f"{s.WAHA_URL.rstrip('/')}{path}", json=json, headers={"X-Api-Key": s.WAHA_API_KEY}
            )
    except httpx.HTTPError as exc:
        logger.error("WAHA %s gagal: %s", path, exc)
        return None
    if resp.status_code >= 400:
        logger.error("WAHA %s %s: %s", path, resp.status_code, resp.text[:300])
        return None
    return resp


async def phone_for_lid(lid: str) -> Optional[str]:
    """WhatsApp kini bisa mengirim id @lid (bukan nomor); WAHA menyimpan pemetaannya ke nomor."""
    resp = await _request("GET", f"/api/{get_settings().WAHA_SESSION}/lids/{quote(lid, safe='')}")
    pn = (resp.json() or {}).get("pn") if resp else None
    return pn.split("@")[0] if pn else None


async def send_text(chat_id: str, text: str) -> bool:
    resp = await _request(
        "POST", "/api/sendText", {"session": get_settings().WAHA_SESSION, "chatId": chat_id, "text": text}
    )
    return resp is not None
