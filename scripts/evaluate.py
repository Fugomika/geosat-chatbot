"""Pengukuran untuk laporan QA.

    python -m scripts.evaluate intent    # TC-03: akurasi intent + nama kapal dari 30 kalimat uji (target >= 90%)
    python -m scripts.evaluate latency   # TC-15: 30 permintaan berurutan, p95 <= 10 detik
    python -m scripts.evaluate load      # TC-17: 10 pengirim x 3 permintaan bersamaan, >= 95% <= 10 detik

Memakai basis data, LLM, dan Open-Meteo yang dikonfigurasi di .env. Pengiriman WhatsApp diganti pencatat.
Untuk latency/load dipakai nomor dari dev/mock_bot_views.sql.
"""
import asyncio
import itertools
import json
import re
import sqlite3
import statistics
import sys
import time

from app import geosat, main, store, whatsapp
from app.config import get_settings
from app.llm_service import classify, warm_up
from app.utils import format_date_wib

SHIPS = ["KM Bahari Jaya", "KM Samudra Indah", "KM Laut Biru", "KM Nusantara"]

# (kalimat, intent yang diharapkan, kapal yang diharapkan atau "" bila tidak disebut)
CASES = [
    ("Bahari Jaya lagi di mana?", "position", "KM Bahari Jaya"),
    ("lokasi kapal dong", "position", ""),
    ("posisi KM Samudra Indah sekarang", "position", "KM Samudra Indah"),
    ("kapal laut biru udah sampai mana", "position", "KM Laut Biru"),
    ("tolong kirim koordinat nusantara", "position", "KM Nusantara"),
    ("kecepatan bahari jaya berapa knot?", "position", "KM Bahari Jaya"),
    ("share lokasi kapal saya", "position", ""),
    ("min, samudra indah posisinya di mana ya", "position", "KM Samudra Indah"),
    ("kapal saya lagi di mana sekarang?", "position", ""),
    ("di mana KM Laut Biru", "position", "KM Laut Biru"),
    ("cuaca di sekitar KM Bahari Jaya", "weather", "KM Bahari Jaya"),
    ("gimana cuaca di laut biru?", "weather", "KM Laut Biru"),
    ("ombaknya tinggi gak di sekitar samudra indah", "weather", "KM Samudra Indah"),
    ("angin di lokasi kapal kencang?", "weather", ""),
    ("prakiraan cuaca nusantara hari ini", "weather", "KM Nusantara"),
    ("lagi hujan gak di posisi bahari jaya", "weather", "KM Bahari Jaya"),
    ("kondisi laut di sekitar kapal gimana", "weather", ""),
    ("data sensor Bahari Jaya", "sensor", "KM Bahari Jaya"),
    ("BBM kapal Bahari Jaya tinggal berapa?", "sensor", "KM Bahari Jaya"),
    ("rpm mesin samudra indah", "sensor", "KM Samudra Indah"),
    ("solar laut biru masih banyak?", "sensor", "KM Laut Biru"),
    ("tegangan aki kapal berapa volt", "sensor", ""),
    ("suhu mesin nusantara normal gak", "sensor", "KM Nusantara"),
    ("cek bahan bakar kapal", "sensor", ""),
    ("cek tagihan kapal saya", "out_of_scope", ""),
    ("minta faktur pajak bulan ini", "out_of_scope", ""),
    ("perangkat di kapal saya error, data gak masuk", "out_of_scope", ""),
    ("menu", "help", ""),
    ("wkwk oke deh", "unknown", ""),
    ("resep nasi goreng dong", "unknown", ""),
]


async def eval_intent() -> None:
    correct = 0
    durations = []
    for text, want_intent, want_ship in CASES:
        started = time.monotonic()
        try:
            got = await classify(text, SHIPS)
        except Exception as exc:
            got = {"intent": f"error:{exc.__class__.__name__}", "ship_name": ""}
        durations.append(time.monotonic() - started)
        ship_ok = _same_ship(got["ship_name"], want_ship)
        ok = got["intent"] == want_intent and ship_ok
        correct += ok
        print(json.dumps({"ok": ok, "text": text, "want": [want_intent, want_ship],
                          "got": [got["intent"], got["ship_name"]], "s": round(durations[-1], 2)},
                         ensure_ascii=False))
    s = get_settings()
    model = f"{s.ANTHROPIC_MODEL} (Claude API)" if s.ANTHROPIC_API_KEY else f"{s.LLM_MODEL} @ {s.LLM_BASE_URL}"
    print(f"\nModel: {model}")
    print(f"Akurasi: {correct}/{len(CASES)} = {correct / len(CASES):.0%} (target >= 90%)")
    print(f"Waktu LLM: median {statistics.median(durations):.2f} s, maks {max(durations):.2f} s")


def _same_ship(got: str, want: str) -> bool:
    if not want:
        return not got
    from app.geosat import match_vessel

    hit = match_vessel([{"name": n} for n in SHIPS], got or "")
    return bool(hit) and hit["name"] == want


async def _timed_requests(pairs: list[tuple[str, str]], concurrent: bool) -> list[tuple[float, bool]]:
    """Durasi tiap permintaan dan apakah balasannya jawaban yang diminta (status ok, bukan pesan gagal/batas/menu)."""
    store.init()
    durations: dict[str, float] = {}
    started_at: dict[str, float] = {}

    async def record(to_phone: str, text: str) -> bool:
        return True

    whatsapp.send_text = record
    started = time.time()
    ids = itertools.count()

    async def one(phone: str, text: str) -> None:
        mid = f"eval.{time.time()}.{next(ids)}"
        started_at[mid] = time.monotonic()
        await main.handle_message({"from": phone, "id": mid, "type": "text", "text": {"body": text}},
                                  started_at[mid])
        durations[mid] = time.monotonic() - started_at[mid]

    if concurrent:
        await asyncio.gather(*(one(p, t) for p, t in pairs))
    else:
        for p, t in pairs:
            await one(p, t)
    conn = sqlite3.connect(get_settings().BOT_DB_PATH)
    statuses = [row[0] for row in conn.execute(
        "SELECT status FROM request_logs WHERE created_at >= ? ORDER BY id", (started,))]
    conn.close()
    ok = [status == "ok" for status in statuses]
    return list(zip(durations.values(), ok))


def _report(name: str, results: list[tuple[float, bool]]) -> None:
    durations = [d for d, _ in results]
    within = sum(d <= 10 and ok for d, ok in results)
    failed = sum(not ok for _, ok in results)
    ordered = sorted(durations)
    p95 = ordered[max(0, int(round(0.95 * len(ordered))) - 1)]
    print(f"{name}: {len(durations)} permintaan, median {statistics.median(durations):.2f} s, "
          f"p95 {p95:.2f} s, maks {max(durations):.2f} s, tidak berhasil: {failed}, "
          f"berhasil <= 10 s: {within}/{len(durations)} ({within / len(durations):.0%}, target >= 95%)")


PROMPTS = ["posisi bahari jaya", "cuaca di sekitar samudra indah", "data sensor bahari jaya"]


async def eval_latency() -> None:
    pairs = [("6281234567890", PROMPTS[i % 3]) for i in range(30)]
    _report("TC-15 berurutan", await _timed_requests(pairs, concurrent=False))


async def eval_load() -> None:
    pairs = [(f"628120000000{sender}", PROMPTS[n]) for sender in range(10) for n in range(3)]
    _report("TC-17 bersamaan", await _timed_requests(pairs, concurrent=True))


def _num(text: str) -> float:
    return float(text.replace(".", "").replace(",", "."))


def _check_position(reply: str, v: dict) -> list[str]:
    m = re.search(r"Koordinat: (\S+), (\S+)\nKecepatan: (\S+) knot \| Haluan: (\d+)°.*\nLaporan terakhir: (.+)", reply)
    if not m:
        return ["format posisi tidak dikenali"]
    errors = []
    if float(m[1]) != round(float(v["lat"]), 5) or float(m[2]) != round(float(v["lon"]), 5):
        errors.append(f"koordinat {m[1]}, {m[2]} != {v['lat']}, {v['lon']}")
    if abs(_num(m[3]) - float(v["speed_knot"])) > 0.05:
        errors.append(f"kecepatan {m[3]} != {v['speed_knot']}")
    if int(m[4]) != round(float(v["heading"])):
        errors.append(f"haluan {m[4]} != {v['heading']}")
    if m[5] != format_date_wib(v["reported_at_wib"]):
        errors.append(f"waktu {m[5]} != {v['reported_at_wib']}")
    return errors


def _check_sensor(reply: str, v: dict, log: dict) -> list[str]:
    expected = {
        r"RPM mesin 1: ([\d.]+)": log["rpm1"], r"RPM mesin 2: ([\d.]+)": log["rpm2"],
        r"BBM: ([\d.]+) L": log["fuel_volume_l"], r"kapasitas ([\d.]+) L": v["fuel_tank_capacity_l"],
        r"Suhu ruang mesin: ([\d.,]+)": log["ambient_temp"], r"Suhu perangkat: ([\d.,]+)": log["box_temp"],
        r"Tegangan: ([\d.,]+) V": log["voltage_v"], r"Arus: ([\d.,]+) A": log["current_a"],
    }
    errors = []
    for pattern, source in expected.items():
        m = re.search(pattern, reply)
        if source is None:
            if m:
                errors.append(f"{pattern} tampil padahal data kosong")
        elif not m or abs(_num(m[1]) - float(source)) > 0.05:
            errors.append(f"{pattern}: {m[1] if m else 'tidak ada'} != {source}")
    return errors


async def eval_data() -> None:
    """TC-14: 20 respons dibandingkan dengan nilai mentah di basis data pada waktu yang sama."""
    store.init()
    replies: list[str] = []

    async def record(to_phone: str, text: str) -> bool:
        replies.append(text)
        return True

    whatsapp.send_text = record
    phone = "6281234567890"
    vessels = {v["name"]: v for v in geosat.list_vessels(geosat.find_member_ids(phone))}
    plan = [("posisi", name) for name in vessels for _ in range(3)]
    plan += [("data sensor", name) for name, v in vessels.items() if v["has_sensor"] for _ in range(4)]
    ok = 0
    for i, (kind, name) in enumerate(plan[:20], 1):
        await main.handle_message({"from": phone, "id": f"tc14.{time.time()}.{i}", "type": "text",
                                   "text": {"body": f"{kind} {name}"}}, time.monotonic())
        reply = replies[-1]
        v = vessels[name]
        if kind == "posisi":
            errors = _check_position(reply, v)
        else:
            errors = _check_sensor(reply, v, geosat.latest_sensor(v["mobile_id"]))
        ok += not errors
        print(f"{i:2d}. {kind} {name}: {'sesuai' if not errors else '; '.join(errors)}")
    print(f"\nTC-14 kesesuaian data: {ok}/{len(plan[:20])} respons sesuai data sumber (target 100%)")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "intent"
    asyncio.run(warm_up())
    modes = {"intent": eval_intent, "latency": eval_latency, "load": eval_load, "data": eval_data}
    asyncio.run(modes[mode]())
