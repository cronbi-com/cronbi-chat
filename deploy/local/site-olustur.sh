#!/usr/bin/env bash
# Yerel siteyi bir kez kurar. Site varsa hiçbir şey yapmaz.
set -euo pipefail
cd /home/frappe/frappe-bench

ISARET="sites/${SITE_NAME}/.kuruldu"

if [ -f "${ISARET}" ]; then
  echo "Site zaten var: ${SITE_NAME}"
  exit 0
fi

# Yarım kalmış bir kurulum varsa --force onu temizler.
bench new-site "${SITE_NAME}" \
  --force \
  --mariadb-user-host-login-scope='%' \
  --db-root-username=root \
  --db-root-password="${DB_ROOT_PASSWORD}" \
  --admin-password="${ADMIN_PASSWORD}" \
  --install-app raven \
  --install-app cronbi_chat

bench --site "${SITE_NAME}" set-config host_name "http://${SITE_NAME}:${WEB_PORT}"
# Yerel site hiç e-posta göndermez.
bench --site "${SITE_NAME}" set-config mute_emails 1 --parse
touch "${ISARET}"
echo "Site kuruldu: ${SITE_NAME}"
