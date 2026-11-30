# GEOSAT WhatsApp Chatbot

Chatbot WhatsApp untuk client GEOSAT: tanya posisi, cuaca, dan data sensor kapal dengan bahasa sehari-hari.
Proyek Computing Project Kelompok 6 (S1 Informatika PJJ, Telkom University). Spesifikasi: SRS v1.1.

## Arsitektur

```
Client WhatsApp
  -> Meta WhatsApp Cloud API -> POST /webhook (verifikasi X-Hub-Signature-256)
  -> batas permintaan per nomor (SQLite)
  -> cari akun + kapal dari nomor (MySQL GEOSAT, view bot_*, akun baca-saja)
  -> LLM Qwen2.5 3B via Ollama: hanya intent + nama kapal (function calling)
  -> sistem cek kapal ada di daftar milik client
  -> ambil data (view bot_* / Open-Meteo) -> susun balasan dari template
  -> Meta WhatsApp Cloud API -> Client
```

Prinsip: otorisasi dan semua angka di balasan dikerjakan kode, bukan LLM. LLM tidak menerima nomor telepon.

| Modul | Isi |
|---|---|
| `app/main.py` | Webhook dan alur percakapan (UC-01, UC-02, UC-06) |
| `app/intents/` | Satu modul per intent: `position.py` (UC-03), `weather.py` (UC-04), `sensor.py` (UC-05) |
| `app/llm_service.py` | Klasifikasi intent, endpoint utama + cadangan |
| `app/geosat.py` | Query view `bot_accounts`, `bot_vessels`, `bot_sensor_log`; pencocokan nama kapal |
| `app/store.py` | SQLite milik bot: konteks 15 menit, log 30 hari, batas permintaan, dedup webhook |
| `app/messages.py` | Teks balasan tetap |
| `dev/mock_bot_views.sql` | Data ilustrasi berbentuk view `bot_*` untuk pengembangan |

## Menjalankan dengan Docker

Kebutuhan: Docker + Docker Compose, RAM bebas sekitar 4 GB untuk Qwen2.5 3B.

```bash
cp .env.example .env            # isi nilai WhatsApp; untuk mock biarkan GEOSAT_DB_HOST=mock-db
docker compose --profile dev up -d          # bot + ollama + MySQL mock
docker compose exec ollama ollama pull qwen2.5:3b
curl localhost:8000/health
```

Produksi/uji dengan data GEOSAT: hapus `--profile dev`, isi `GEOSAT_DB_HOST` dengan alamat server basis data
(lewat SSH tunnel atau Tailscale) dan kredensial `chatbot_ro`.

Webhook Meta butuh URL HTTPS publik yang meneruskan ke port 8000 (reverse proxy seperti Caddy, atau
Cloudflare Tunnel). Di Meta for Developers: WhatsApp > Configuration > Callback URL `https://<domain>/webhook`,
Verify token = `WA_VERIFY_TOKEN`, subscribe field `messages`.

## Konfigurasi

Semua lewat environment variable (lihat `.env.example`). Nilai bawaan mengikuti SRS v1.1:

| Variabel | Bawaan | Acuan |
|---|---|---|
| `EXTERNAL_TIMEOUT_SECONDS` | 8 | SRS 3.4 |
| `CONTEXT_TTL_MINUTES` | 15 | SRS-FR-11 |
| `LOG_RETENTION_DAYS` | 30 | SRS-NFR-08 |
| `RATE_LIMIT_MAX` / `RATE_LIMIT_WINDOW_MINUTES` | 30 / 10 | SRS-FR-25 |
| `STALE_POSITION_HOURS` | 3 | SRS-FR-13, sama dengan status "online" geotraking |
| `ANTHROPIC_API_KEY` / `ANTHROPIC_MODEL` | kosong / `claude-haiku-5-5` | LLM utama bila key diisi; Ollama (`LLM_*`) menjadi cadangan |
| `LLM_FALLBACK_*` | kosong | Opsional, dipakai bila Ollama gagal |

## Pengujian

```bash
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest -q                       # skenario TC otomatis, tanpa layanan eksternal
.venv/bin/ruff check .

# Butuh mock DB + Ollama berjalan (GEOSAT_DB_HOST=127.0.0.1, GEOSAT_DB_PORT=3317, LLM_BASE_URL=http://127.0.0.1:11434/v1)
.venv/bin/python -m scripts.chat --phone 6281234567890 "posisi kapal" "2" "cuacanya gimana?"
.venv/bin/python -m scripts.evaluate intent     # TC-03
.venv/bin/python -m scripts.evaluate latency    # TC-15
.venv/bin/python -m scripts.evaluate load       # TC-17
```

Waktu pada data mock dibuat relatif terhadap saat container MySQL pertama kali dibuat. Setelah 3 jam posisi akan
dianggap tidak terkini; buat ulang container `mock-db` untuk menyegarkan.

Nomor uji pada data mock: `6281234567890` (4 kapal dari 2 akun), `6281111111111` (1 kapal).

## Deploy di VPS kecil (dipakai untuk demo)

VPS 2 GB RAM tidak cukup untuk Qwen2.5 3B, jadi LLM dijalankan di mesin lain dan dibuka ke VPS lewat reverse SSH
tunnel (port Ollama tidak pernah terbuka ke internet):

```bash
# di VPS (root repo): bot + Caddy (HTTPS otomatis) + MySQL mock
echo "BOT_DOMAIN=geosat.fugomika.dev" >> .env      # opsional, ini nilai bawaan
docker compose -f deploy/docker-compose.vps.yml --profile dev up -d --build

# di mesin yang menjalankan Ollama
VPS=user@host KEY=~/.ssh/key.pem ./deploy/llm-tunnel.sh
```

Caddy hanya meneruskan `/`, `/health`, dan `/webhook`. Bila tunnel LLM putus, bot tetap membalas dengan menu
bernomor (SRS-FR-23).

## Kanal uji Telegram (sementara)

Selama akun WhatsApp Business belum terverifikasi Meta, bot bisa diuji lewat Telegram tanpa mengubah logika:
pesan Telegram diubah ke bentuk pesan WhatsApp. Client membagikan nomornya sendiri sekali (tombol "Bagikan
nomor telepon"; kontak orang lain ditolak), lalu validasi kewenangan berjalan seperti di WhatsApp.

1. Buat bot lewat @BotFather, isi `TELEGRAM_BOT_TOKEN` dan `TELEGRAM_WEBHOOK_SECRET` (acak) di `.env`.
2. Daftarkan webhook: `curl https://api.telegram.org/bot<TOKEN>/setWebhook -d url=https://<domain>/telegram/webhook -d secret_token=<SECRET>`
