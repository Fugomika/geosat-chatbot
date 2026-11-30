#!/usr/bin/env bash
# Dijalankan di mesin yang menjalankan Ollama (mis. Mac). Membuka 127.0.0.1:11434 di VPS ke Ollama lokal,
# dan menyambung ulang otomatis bila koneksi putus. Port Ollama tidak pernah terbuka ke internet.
#   VPS=fugomika@103.150.92.170 KEY=~/.ssh/geosat-vps.pem ./deploy/llm-tunnel.sh
set -u
: "${VPS:?isi VPS=user@host}"
# Opsional: DB_TARGET=host:port meneruskan MySQL GEOSAT yang terjangkau dari mesin ini (mis. lewat ZeroTier)
# ke 127.0.0.1:3318 di VPS. Port MySQL tidak terbuka ke internet.
FORWARDS=(-R 127.0.0.1:11434:127.0.0.1:11434)
[ -n "${DB_TARGET:-}" ] && FORWARDS+=(-R "127.0.0.1:3318:${DB_TARGET}")
KEY_ARGS=()
[ -n "${KEY:-}" ] && KEY_ARGS=(-i "$KEY" -o IdentitiesOnly=yes)

while true; do
  ssh "${KEY_ARGS[@]}" -N \
    -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=3 \
    "${FORWARDS[@]}" "$VPS"
  echo "$(date '+%F %T') tunnel putus, sambung ulang dalam 5 detik" >&2
  sleep 5
done
