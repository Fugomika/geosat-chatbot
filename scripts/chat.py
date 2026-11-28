"""Uji percakapan tanpa WhatsApp: basis data, LLM, dan Open-Meteo asli; balasan dicetak ke terminal.

Dipakai untuk demo, screenshot, dan uji sebelum nomor WhatsApp siap.

    python -m scripts.chat --phone 6281234567890              # interaktif
    python -m scripts.chat --phone 6281234567890 "posisi kapal" "2" "cuacanya gimana?"
"""
import argparse
import asyncio
import itertools
import time

from app import main, store, whatsapp
from app.llm_service import warm_up

_ids = itertools.count()


async def run(phone: str, texts: list[str]) -> None:
    store.init()
    await warm_up()

    async def print_reply(to_phone: str, text: str) -> bool:
        print(f"\nBot:\n{text}\n")
        return True

    whatsapp.send_text = print_reply

    async def one(text: str) -> None:
        print(f"Client: {text}")
        started = time.monotonic()
        message = {"from": phone, "id": f"cli.{time.time()}.{next(_ids)}", "type": "text", "text": {"body": text}}
        await main.handle_message(message, started)
        print(f"({time.monotonic() - started:.1f} detik)")

    if texts:
        for text in texts:
            await one(text)
        return
    while True:
        try:
            text = input("Client> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if text:
            await one(text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--phone", default="6281234567890")
    parser.add_argument("texts", nargs="*")
    args = parser.parse_args()
    asyncio.run(run(args.phone, args.texts))
