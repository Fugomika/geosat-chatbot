# GEOSAT WhatsApp Chatbot

Chatbot WhatsApp untuk client GEOSAT: tanya posisi, cuaca, dan data sensor kapal dengan bahasa sehari-hari.
Proyek Computing Project Kelompok 6 (S1 Informatika PJJ, Telkom University). Spesifikasi: SRS v1.1.

## Arsitektur

```
Client WhatsApp
  -> kanal masuk: WAHA (nomor bot sebagai perangkat tertaut, POST /waha/webhook, HMAC SHA-512)
                  atau WhatsApp Cloud API (POST /webhook, X-Hub-Signature-256) setelah verifikasi Meta
  -> batas permintaan per nomor (SQLite)
  -> cari akun + kapal dari nomor (MySQL GEOSAT, view bot_*, akun baca-saja chatbot_ro)
  -> LLM: hanya intent + nama kapal (function calling)
       utama Claude Haiku 5.5 (Claude API), cadangan Qwen2.5 3B via Ollama
  -> sistem cek kapal ada di daftar milik client
  -> ambil data (view bot_* / Open-Meteo) -> susun balasan dari template
  -> kanal yang sama -> Client
```

Prinsip: otorisasi dan semua angka di balasan dikerjakan kode, bukan LLM. Sapaan, nomor menu, dan pertanyaan
daftar kapal dijawab tanpa LLM.

Data yang dikirim ke LLM hanya isi pesan dan daftar nama kapal milik pengirim. Nomor telepon, posisi, dan data
sensor tidak pernah dikirim ke LLM.

| Modul | Isi |
|---|---|
| `app/main.py` | Webhook dan alur percakapan (UC-01, UC-02, UC-06) |
| `app/intents/` | Satu modul per intent: `position.py` (UC-03), `weather.py` (UC-04), `sensor.py` (UC-05) |
| `app/llm_service.py` | Klasifikasi intent: Claude (bila key diisi), lalu endpoint kompatibel OpenAI (Ollama) |
| `app/geosat.py` | Query view `bot_accounts`, `bot_vessels`, `bot_sensor_log`; pencocokan nama kapal |
| `app/store.py` | SQLite milik bot: konteks 15 menit, log 30 hari, batas permintaan, dedup webhook |
| `app/messages.py` | Teks balasan tetap |
| `app/whatsapp.py`, `app/waha.py`, `app/telegram.py` | Kanal: Cloud API, WAHA, dan kanal uji Telegram |
| `scripts/chat.py`, `scripts/evaluate.py` | Percakapan dari terminal dan pengukuran TC-03/14/15/17 |
| `dev/mock_bot_views.sql` | Data ilustrasi berbentuk view `bot_*` untuk pengembangan |

## Menjalankan dengan Docker

Kebutuhan: Docker + Docker Compose. Dengan `ANTHROPIC_API_KEY` terisi, Ollama hanya cadangan; tanpa key, siapkan
RAM bebas sekitar 4 GB untuk Qwen2.5 3B.

```bash
cp .env.example .env            # isi ANTHROPIC_API_KEY; untuk mock biarkan GEOSAT_DB_HOST=mock-db
docker compose --profile dev up -d          # bot + ollama + MySQL mock
docker compose exec ollama ollama pull qwen2.5:3b   # cadangan LLM
curl localhost:8000/health
```

Produksi/uji dengan data GEOSAT: hapus `--profile dev`, isi `GEOSAT_DB_HOST` dengan alamat server basis data
(lewat SSH tunnel atau Tailscale) dan kredensial `chatbot_ro`.

Kanal Cloud API (setelah verifikasi bisnis Meta) butuh URL HTTPS publik yang meneruskan ke port 8000 (reverse proxy seperti Caddy, atau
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

# Butuh mock DB (GEOSAT_DB_HOST=127.0.0.1, GEOSAT_DB_PORT=3317) dan LLM: ANTHROPIC_API_KEY atau Ollama di LLM_BASE_URL
.venv/bin/python -m scripts.chat --phone 6281234567890 "posisi kapal" "2" "cuacanya gimana?"
.venv/bin/python -m scripts.evaluate intent     # TC-03
.venv/bin/python -m scripts.evaluate data       # TC-14
.venv/bin/python -m scripts.evaluate latency    # TC-15
.venv/bin/python -m scripts.evaluate load       # TC-17
```

Waktu pada data mock dibuat relatif terhadap saat container MySQL pertama kali dibuat. Setelah 3 jam posisi akan
dianggap tidak terkini; buat ulang container `mock-db` untuk menyegarkan.

Nomor uji pada data mock: `6281234567890` (4 kapal dari 2 akun), `6281111111111` (1 kapal).

## Deploy di VPS kecil (dipakai untuk demo)

VPS 2 GB RAM tidak cukup untuk model lokal, jadi LLM utama memakai Claude API. Basis data GEOSAT dijangkau
langsung lewat ZeroTier: VPS menjadi anggota jaringan ZeroTier yang sama dengan server basis data, dan akun
`chatbot_ro` hanya diizinkan dari IP ZeroTier VPS. Tidak ada port MySQL yang terbuka ke internet.

```bash
# di VPS (root repo): bot + Caddy (HTTPS otomatis) + WAHA
echo "BOT_DOMAIN=geosat.fugomika.dev" >> .env      # opsional, ini nilai bawaan
docker compose -f deploy/docker-compose.vps.yml --profile waha up -d --build
# tambahkan --profile dev untuk MySQL mock

# VPS bergabung ke jaringan ZeroTier (lalu setujui di ZeroTier Central)
sudo zerotier-cli join <network-id>
# .env: GEOSAT_DB_HOST=<IP ZeroTier server MySQL>, GEOSAT_DB_PORT=3306
```

Alternatif bila VPS tidak bisa bergabung ke ZeroTier: mesin lain yang menjangkau MySQL (dan Ollama cadangan) membuka
reverse SSH tunnel ke VPS. Kekurangannya, bot ikut mati bila mesin itu mati.

```bash
VPS=user@host KEY=~/.ssh/key.pem DB_TARGET=<host-mysql>:3306 ./deploy/llm-tunnel.sh
# di VPS: Ollama di 127.0.0.1:11434, MySQL di 127.0.0.1:3318 (GEOSAT_DB_HOST=127.0.0.1, GEOSAT_DB_PORT=3318)
```

Caddy hanya meneruskan `/`, `/health`, `/webhook`, `/telegram/webhook`, dan `/waha/webhook`. Bila semua LLM gagal,
bot tetap membalas dengan menu bernomor (SRS-FR-23).

## Kanal WhatsApp lewat WAHA

Selama akun WhatsApp Business belum terverifikasi Meta, nomor bot ditautkan ke WAHA sebagai perangkat tertaut.
Logika bot sama: pesan WAHA diubah ke bentuk pesan Cloud API. Nomor pengirim berasal dari WhatsApp (id `@lid`
diterjemahkan ke nomor lewat API WAHA), jadi tidak ada langkah menautkan nomor.

1. Buat `deploy/waha.env` (tidak masuk git, `chmod 600`):
   `WAHA_API_KEY=sha512:<hash key>`, `WHATSAPP_HOOK_HMAC_KEY=<acak>`, `WAHA_DASHBOARD_USERNAME`,
   `WAHA_DASHBOARD_PASSWORD`, `WHATSAPP_SWAGGER_ENABLED=False`.
2. Di `.env` bot: `WAHA_URL=http://127.0.0.1:3000`, `WAHA_API_KEY=<key asli>`, `WAHA_WEBHOOK_HMAC_KEY=<sama dengan
   WHATSAPP_HOOK_HMAC_KEY>`.
3. Jalankan dengan `--profile waha`, mulai sesi `default`, lalu pindai QR dari WhatsApp nomor bot
   (Perangkat tertaut > Tautkan perangkat). Port 3000 hanya terbuka di 127.0.0.1.

## Kanal uji Telegram (sementara)

Selama akun WhatsApp Business belum terverifikasi Meta, bot bisa diuji lewat Telegram tanpa mengubah logika:
pesan Telegram diubah ke bentuk pesan WhatsApp. Client membagikan nomornya sendiri sekali (tombol "Bagikan
nomor telepon"; kontak orang lain ditolak), lalu validasi kewenangan berjalan seperti di WhatsApp.

1. Buat bot lewat @BotFather, isi `TELEGRAM_BOT_TOKEN` dan `TELEGRAM_WEBHOOK_SECRET` (acak) di `.env`.
2. Daftarkan webhook: `curl https://api.telegram.org/bot<TOKEN>/setWebhook -d url=https://<domain>/telegram/webhook -d secret_token=<SECRET>`
