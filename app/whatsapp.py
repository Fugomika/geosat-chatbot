"""Kirim pesan teks melalui WhatsApp Cloud API (SRS-FR-02)."""
import logging

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

MAX_LENGTH = 4096


async def send_text(to_phone: str, text: str) -> bool:
    s = get_settings()
    payload = {
        "messaging_product": "whatsapp",
        "to": to_phone,
        "type": "text",
        "text": {"body": text[:MAX_LENGTH]},
    }
    try:
        async with httpx.AsyncClient(timeout=s.EXTERNAL_TIMEOUT_SECONDS) as client:
            resp = await client.post(
                f"{s.WA_GRAPH_URL}/{s.WA_PHONE_NUMBER_ID}/messages",
                json=payload,
                headers={"Authorization": f"Bearer {s.WA_TOKEN}"},
            )
    except httpx.HTTPError as exc:
        logger.error("Gagal mengirim pesan WhatsApp: %s", exc)
        return False
    if resp.status_code >= 400:
        logger.error("WhatsApp API %s: %s", resp.status_code, resp.text[:500])
        return False
    return True
