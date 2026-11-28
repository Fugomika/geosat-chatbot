#!/usr/bin/env bash
# Dijalankan di mesin yang menjalankan Ollama (mis. Mac). Membuka 127.0.0.1:11434 di VPS ke Ollama lokal,
# dan menyambung ulang otomatis bila koneksi putus. Port Ollama tidak pernah terbuka ke internet.
#   VPS=fugomika@103.150.92.170 KEY=~/.ssh/geosat-vps.pem ./deploy/llm-tunnel.sh
set -u
: "${VPS:?isi VPS=user@host}"
KEY_ARGS=()
[ -n "${KEY:-}" ] && KEY_ARGS=(-i "$KEY" -o IdentitiesOnly=yes)

while true; do
  ssh "${KEY_ARGS[@]}" -N \
    -o ExitOnForwardFailure=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=3 \
    -R 127.0.0.1:11434:127.0.0.1:11434 "$VPS"
  echo "$(date '+%F %T') tunnel putus, sambung ulang dalam 5 detik" >&2
  sleep 5
done
