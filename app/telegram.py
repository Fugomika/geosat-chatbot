"""Kanal uji Telegram (sementara, selama akun WhatsApp Business belum terverifikasi).

Logika bot tetap sama: pesan Telegram diubah ke bentuk pesan WhatsApp lalu diproses oleh app.main.
Telegram tidak memberi nomor pengirim, jadi client membagikan kontaknya sendiri sekali, lalu chat_id
dipetakan ke nomor itu dan validasi kewenangan (UC-01) berjalan seperti biasa.
"""
import html
import logging
import re
from typing import Any, Optional

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

API = "https://api.telegram.org/bot{token}/{method}"
MAX_LENGTH = 4096

ASK_CONTACT_KEYBOARD = {
    "keyboard": [[{"text": "Bagikan nomor telepon", "request_contact": True}]],
    "resize_keyboard": True,
    "one_time_keyboard": True,
}
REMOVE_KEYBOARD = {"remove_keyboard": True}


def to_html(text: str) -> str:
    """Format WhatsApp (*tebal*) ke HTML Telegram; teks lain di-escape."""
    return re.sub(r"\*([^*\n]+)\*", r"<b>\1</b>", html.escape(text, quote=False))


async def call(method: str, payload: dict[str, Any]) -> bool:
    s = get_settings()
    try:
        async with httpx.AsyncClient(timeout=s.EXTERNAL_TIMEOUT_SECONDS) as client:
            resp = await client.post(API.format(token=s.TELEGRAM_BOT_TOKEN, method=method), json=payload)
    except httpx.HTTPError as exc:
        logger.error("Telegram %s gagal: %s", method, exc)
        return False
    if resp.status_code >= 400:
        logger.error("Telegram %s %s: %s", method, resp.status_code, resp.text[:300])
        return False
    return True


async def send_text(chat_id: int, text: str, keyboard: Optional[dict[str, Any]] = None) -> bool:
    payload: dict[str, Any] = {
        "chat_id": chat_id,
        "text": to_html(text)[:MAX_LENGTH],
        "parse_mode": "HTML",
        "link_preview_options": {"is_disabled": True},
    }
    if keyboard:
        payload["reply_markup"] = keyboard
    return await call("sendMessage", payload)
