"""Webhook WhatsApp dan alur percakapan (SRS-FR-01..25, UC-01..UC-06)."""
import asyncio
import hmac
import json
import logging
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Optional

from fastapi import BackgroundTasks, FastAPI, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse

from app import geosat, messages, store, telegram, waha, whatsapp
from app.config import get_settings
from app.intents import HANDLERS, MENU_NUMBERS, sensor
from app.intents.weather import WeatherUnavailable
from app.llm_service import LLMUnavailable, classify, warm_up
from app.utils import mask_number, normalize_phone, verify_webhook_signature

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("geosat")

LIST_WORDS = {"apa saja", "apa aja", "berapa", "daftar", "jumlah", "list"}
INFO_WORDS = {"mana", "posisi", "lokasi", "kecepatan", "cuaca", "angin", "ombak", "gelombang", "sensor", "bbm",
              "solar", "bahan bakar", "rpm", "suhu", "tegangan", "aki", "arus"}
GREETINGS = {"halo", "hallo", "hai", "hi", "hello", "menu", "bantuan", "help", "mulai", "start", "p"}
PURGE_INTERVAL_SECONDS = 6 * 3600


async def _purge_loop() -> None:
    while True:
        try:
            store.purge_expired()
        except Exception:
            logger.exception("Gagal membersihkan data kedaluwarsa")
        await asyncio.sleep(PURGE_INTERVAL_SECONDS)


@asynccontextmanager
async def lifespan(_: FastAPI):
    store.init()
    tasks = [asyncio.create_task(_purge_loop()), asyncio.create_task(warm_up())]
    yield
    for task in tasks:
        task.cancel()


app = FastAPI(title="GEOSAT WhatsApp Bot", lifespan=lifespan)


@app.get("/")
async def root() -> HTMLResponse:
    """Halaman sederhana untuk validasi website bisnis oleh Meta."""
    return HTMLResponse(
        '<!DOCTYPE html><html lang="id"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>GEOSAT Chatbot</title></head><body><h1>GEOSAT</h1>"
        "<p>Sistem Reporting Satelit Kapal Berbasis LLM melalui WhatsApp.</p></body></html>"
    )


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/webhook")
async def verify_webhook(
    hub_mode: str = Query("", alias="hub.mode"),
    hub_verify_token: str = Query("", alias="hub.verify_token"),
    hub_challenge: str = Query("", alias="hub.challenge"),
) -> PlainTextResponse:
    if hub_mode == "subscribe" and hub_verify_token == get_settings().WA_VERIFY_TOKEN:
        return PlainTextResponse(hub_challenge)
    return PlainTextResponse("Forbidden", status_code=403)


@app.post("/webhook")
async def receive_webhook(request: Request, background: BackgroundTasks) -> JSONResponse:
    received_at = time.monotonic()
    body = await request.body()
    if not verify_webhook_signature(body, request.headers.get("X-Hub-Signature-256"), get_settings().WA_APP_SECRET):
        logger.warning("Tanda tangan webhook tidak valid")
        return JSONResponse({"error": "invalid signature"}, status_code=401)
    try:
        payload = json.loads(body)
    except ValueError:
        return JSONResponse({"error": "invalid json"}, status_code=400)

    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            for status in change.get("value", {}).get("statuses", []):
                # Meta menerima permintaan kirim lebih dulu; kegagalan antar baru dilaporkan lewat status ini.
                if status.get("status") == "failed":
                    logger.error("Pesan gagal terkirim: %s", json.dumps(status.get("errors"), ensure_ascii=False))
            for message in change.get("value", {}).get("messages", []):
                message_id = message.get("id")
                if message_id and not store.mark_processed(message_id):
                    continue
                background.add_task(handle_message, message, received_at)
    # Balas 200 secepatnya; Meta mengirim ulang webhook yang tidak segera dibalas.
    return JSONResponse({"status": "ok"})


@app.post("/telegram/webhook")
async def receive_telegram(request: Request, background: BackgroundTasks) -> JSONResponse:
    """Kanal uji Telegram. Header rahasia setWebhook menggantikan tanda tangan Meta (SRS-FR-01)."""
    received_at = time.monotonic()
    s = get_settings()
    if not s.TELEGRAM_BOT_TOKEN or not s.TELEGRAM_WEBHOOK_SECRET:
        return JSONResponse({"error": "not found"}, status_code=404)
    secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
    if not hmac.compare_digest(secret, s.TELEGRAM_WEBHOOK_SECRET):
        logger.warning("Secret webhook Telegram tidak valid")
        return JSONResponse({"error": "invalid secret"}, status_code=401)
    try:
        update = await request.json()
    except ValueError:
        return JSONResponse({"error": "invalid json"}, status_code=400)

    message = update.get("message")
    if message and message.get("chat", {}).get("type") == "private" \
            and store.mark_processed(f"tg.{update.get('update_id')}"):
        background.add_task(handle_telegram, message, received_at)
    return JSONResponse({"status": "ok"})


async def handle_telegram(message: dict[str, Any], received_at: float) -> None:
    chat_id = message["chat"]["id"]
    contact = message.get("contact")
    if contact:
        # Hanya kontak milik pengirim sendiri; kontak orang lain yang diteruskan ditolak.
        if contact.get("user_id") != message.get("from", {}).get("id"):
            await telegram.send_text(chat_id, messages.TG_CONTACT_NOT_OWN, telegram.ASK_CONTACT_KEYBOARD)
            return
        store.link_telegram(chat_id, normalize_phone(contact.get("phone_number", "")))
        await telegram.send_text(chat_id, messages.TG_LINKED, telegram.REMOVE_KEYBOARD)
        message = {**message, "text": "menu"}

    phone = store.telegram_phone(chat_id)
    if not phone:
        await telegram.send_text(chat_id, messages.TG_ASK_CONTACT, telegram.ASK_CONTACT_KEYBOARD)
        return

    text = (message.get("text") or "").strip()
    if text.split("@")[0] in ("/start", "/menu", "/help"):
        text = "menu"
    converted = {"from": phone, "id": f"tg.{chat_id}.{message.get('message_id')}"}
    converted.update({"type": "text", "text": {"body": text}} if text else {"type": "other"})

    async def reply(_phone: str, body: str) -> bool:
        return await telegram.send_text(chat_id, body)

    await handle_message(converted, received_at, send=reply)


@app.post("/waha/webhook")
async def receive_waha(request: Request, background: BackgroundTasks) -> JSONResponse:
    """Kanal demo WAHA. HMAC SHA-512 atas body mentah menggantikan tanda tangan Meta (SRS-FR-01)."""
    received_at = time.monotonic()
    if not waha.enabled():
        return JSONResponse({"error": "not found"}, status_code=404)
    body = await request.body()
    if not waha.verify_hmac(body, request.headers.get("X-Webhook-Hmac")):
        logger.warning("HMAC webhook WAHA tidak valid")
        return JSONResponse({"error": "invalid signature"}, status_code=401)
    try:
        event = json.loads(body)
    except ValueError:
        return JSONResponse({"error": "invalid json"}, status_code=400)

    payload = event.get("payload") or {}
    chat_id = payload.get("from") or ""
    # Hanya chat pribadi dari orang lain; grup, status, dan kanal diabaikan.
    if event.get("event") == "message" and not payload.get("fromMe") \
            and chat_id.endswith(("@c.us", "@lid")) \
            and store.mark_processed(f"waha.{payload.get('id')}"):
        background.add_task(handle_waha, payload, received_at)
    return JSONResponse({"status": "ok"})


async def handle_waha(payload: dict[str, Any], received_at: float) -> None:
    chat_id = payload["from"]
    if chat_id.endswith("@lid"):
        phone = await waha.phone_for_lid(chat_id)
        if not phone:
            logger.warning("Nomor untuk id WhatsApp %s tidak ditemukan", chat_id[-8:])
            await waha.send_text(chat_id, messages.UNREGISTERED)
            return
    else:
        phone = chat_id.split("@")[0]

    text = (payload.get("body") or "").strip()
    converted = {"from": phone, "id": f"waha.{payload.get('id')}"}
    converted.update(
        {"type": "text", "text": {"body": text}} if text and not payload.get("hasMedia") else {"type": "other"}
    )

    async def reply(_phone: str, body: str) -> bool:
        return await waha.send_text(chat_id, body)

    await handle_message(converted, received_at, send=reply)


@dataclass
class Outcome:
    reply: str
    status: str
    intent: Optional[str] = None
    ship_name: Optional[str] = None
    llm_called: bool = False
    db_called: bool = False


async def handle_message(
    message: dict[str, Any],
    received_at: float,
    send: Optional[Callable[[str, str], Awaitable[bool]]] = None,
) -> None:
    phone = normalize_phone(message.get("from", ""))
    if not phone:
        return
    try:
        outcome = await process(phone, message)
    except Exception:
        logger.exception("Gagal memproses pesan dari %s", mask_number(phone))
        outcome = Outcome(messages.INTERNAL_ERROR, "error")

    sent = await (send or whatsapp.send_text)(phone, outcome.reply)
    duration_ms = int((time.monotonic() - received_at) * 1000)
    store.save_log(
        phone,
        outcome.status if sent else f"{outcome.status}|send_failed",
        duration_ms,
        intent=outcome.intent,
        ship_name=outcome.ship_name,
        llm_called=outcome.llm_called,
        db_called=outcome.db_called,
    )


async def process(phone: str, message: dict[str, Any]) -> Outcome:
    # UC-01 alur 2a: batas permintaan dicek sebelum basis data dan LLM dipanggil (SRS-FR-25).
    if store.hit_rate_limit(phone):
        return Outcome(messages.RATE_LIMITED, "rate_limited")

    try:
        member_ids = await asyncio.to_thread(geosat.find_member_ids, phone)
        if not member_ids:
            return Outcome(messages.UNREGISTERED, "unregistered", db_called=True)
        vessels = await asyncio.to_thread(geosat.list_vessels, member_ids)
    except geosat.GeosatUnavailable:
        logger.exception("Basis data GEOSAT tidak dapat diakses")
        return Outcome(messages.GEOSAT_DOWN, "geosat_unavailable", db_called=True)

    if not vessels:
        return Outcome(messages.NO_VESSELS, "no_vessels", db_called=True)

    if message.get("type") != "text":
        return Outcome(messages.NOT_TEXT, "not_text", db_called=True)

    text = (message.get("text", {}).get("body") or "").strip()
    outcome = await process_text(phone, text, vessels)
    outcome.db_called = True
    return outcome


async def process_text(phone: str, text: str, vessels: list[dict[str, Any]]) -> Outcome:
    ctx = store.get_context(phone) or {}
    last_vessel = next((v for v in vessels if v["mobile_id"] == ctx.get("last_mobile_id")), None)

    # UC-02: client sedang memilih kapal untuk permintaan yang tertunda.
    pending = ctx.get("pending_intent")
    if pending:
        choices = candidates(pending, vessels)
        if text.isdigit():
            idx = int(text)
            if 1 <= idx <= len(choices):
                return await run_intent(phone, pending, choices[idx - 1], text)
            return Outcome(messages.vessel_picker(choices), "pending_vessel_choice", intent=pending)
        picked = geosat.match_vessel(choices, text)
        if picked:
            return await run_intent(phone, pending, picked, text)
        store.save_context(phone, ctx.get("last_mobile_id"), None)

    normalized = text.lower().strip(" !.?,")
    llm_called = False
    if normalized in GREETINGS:
        intent, ship_name = "help", ""
    elif "kapal" in normalized and any(w in normalized for w in LIST_WORDS) and not any(
        w in normalized for w in INFO_WORDS
    ):
        intent, ship_name = "list_vessels", ""
    elif normalized in MENU_NUMBERS:
        intent, ship_name = MENU_NUMBERS[normalized], ""
    else:
        llm_called = True
        try:
            result = await classify(text, [v["name"] for v in vessels])
        except LLMUnavailable:
            return Outcome(messages.LLM_DOWN, "llm_unavailable", llm_called=True)
        intent, ship_name = result["intent"], result["ship_name"]

    if intent == "help":
        greeting = normalized in GREETINGS or normalized.split(" ")[0] in GREETINGS
        return Outcome(messages.menu_with_vessels(vessels, greeting), "ok", intent=intent, llm_called=llm_called)
    if intent == "list_vessels":
        return Outcome(messages.vessel_list(vessels), "ok", intent=intent, llm_called=llm_called)
    if intent == "out_of_scope":
        return Outcome(messages.OUT_OF_SCOPE, "out_of_scope", intent=intent, llm_called=llm_called)
    if intent not in HANDLERS:
        return Outcome(messages.UNKNOWN, "unknown", intent="unknown", llm_called=llm_called)

    if ship_name:
        vessel = geosat.match_vessel(vessels, ship_name)
        if vessel is None:
            # SRS-FR-07: nama dari LLM yang tidak ada di daftar kewenangan ditolak tanpa data apa pun.
            return Outcome(messages.vessel_not_found(ship_name), "vessel_not_found", intent=intent,
                           llm_called=llm_called)
    # LLM kadang mengosongkan ship_name walau nama kapal disebut; cari di teks asli, tetap dalam daftar milik client.
    elif picked := geosat.match_vessel(vessels, text):
        vessel = picked
    # Ada kata yang tampak seperti nama kapal tetapi tidak cocok: tolak, jangan jatuh ke kapal terakhir di konteks.
    elif unknown := geosat.unmatched_name(text):
        return Outcome(messages.vessel_not_found(unknown), "vessel_not_found", intent=intent, llm_called=llm_called)
    else:
        choices = candidates(intent, vessels)
        if len(choices) == 1:
            vessel = choices[0]
        elif last_vessel in choices:
            vessel = last_vessel
        elif not choices:
            return Outcome(messages.NO_SENSOR_VESSELS, "ok", intent=intent, llm_called=llm_called)
        else:
            store.save_context(phone, ctx.get("last_mobile_id"), intent)
            return Outcome(messages.vessel_picker(choices), "pending_vessel_choice", intent=intent,
                           llm_called=llm_called)

    outcome = await run_intent(phone, intent, vessel, text)
    outcome.llm_called = llm_called
    return outcome


def candidates(intent: str, vessels: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Pilihan kapal untuk sensor hanya kapal yang perangkatnya mengirim sensor; yang lain pasti "tidak tersedia"."""
    if intent == "sensor":
        return [v for v in vessels if v.get("has_sensor")]
    return vessels


async def run_intent(phone: str, intent: str, vessel: dict[str, Any], question: str = "") -> Outcome:
    store.save_context(phone, vessel["mobile_id"], None)
    try:
        reply = await (sensor.build_reply(vessel, question) if intent == "sensor" else HANDLERS[intent](vessel))
        status = "ok"
    except WeatherUnavailable:
        reply = f"Maaf, informasi cuaca di sekitar {vessel['name']} belum dapat diambil saat ini."
        status = "weather_unavailable"
    except geosat.GeosatUnavailable:
        reply = messages.GEOSAT_DOWN
        status = "geosat_unavailable"
    return Outcome(reply, status, intent=intent, ship_name=vessel["name"])
