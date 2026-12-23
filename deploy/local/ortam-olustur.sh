#!/usr/bin/env bash
# Yerel .env dosyasını rastgele parolalarla üretir. Dosya varsa dokunmaz.
set -euo pipefail
klasor="$(cd "$(dirname "$0")" && pwd)"
hedef="$klasor/.env"
if [ -f "$hedef" ]; then
  echo ".env dosyası zaten var. Dosyaya dokunulmadı."
  exit 0
fi
parola() { LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 32; }
umask 077
cat >"$hedef" <<ENV
SITE_NAME=chat.localhost
WEB_PORT=8520
DB_ROOT_PASSWORD=$(parola)
ADMIN_PASSWORD=$(parola)
ENV
echo ".env dosyası üretildi."
