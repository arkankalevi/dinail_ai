#!/usr/bin/env bash
# Pasang layanan AI di VPS Ubuntu 22.04/24.04. Jalankan dari ROOT folder proyek sebagai root:
#   sudo bash deploy/setup_vps.sh
set -euo pipefail

APP_DIR=/opt/dinail-ai
ENV_FILE=/etc/dinail-ai.env
SRC_DIR="$(cd "$(dirname "$0")/.." && pwd)"

[ "$(id -u)" -eq 0 ] || { echo "Jalankan dengan sudo."; exit 1; }

echo "==> Paket sistem"
apt-get update -y
apt-get install -y python3 python3-venv python3-pip nginx curl rsync libglib2.0-0 libgl1

echo "==> Pengguna dan folder"
id dinail >/dev/null 2>&1 || useradd --system --create-home --shell /usr/sbin/nologin dinail
mkdir -p "$APP_DIR"
rsync -a --delete --exclude 'data/raw' --exclude 'data/synth' --exclude 'tests/web/node_modules' \
      --exclude '__pycache__' --exclude '.git' --exclude 'venv' "$SRC_DIR"/ "$APP_DIR"/

echo "==> Virtualenv dan dependensi (bisa beberapa menit)"
python3 -m venv "$APP_DIR/venv"
"$APP_DIR/venv/bin/pip" install --upgrade pip
"$APP_DIR/venv/bin/pip" install -r "$APP_DIR/requirements.txt"
chown -R dinail:dinail "$APP_DIR"

echo "==> Konfigurasi ($ENV_FILE)"
if [ ! -f "$ENV_FILE" ]; then
  KEY="$(python3 -c 'import secrets;print(secrets.token_urlsafe(32))')"
  printf 'API_KEY=%s\nMAX_UPLOAD_MB=10\n' "$KEY" > "$ENV_FILE"
  chmod 640 "$ENV_FILE"; chown root:dinail "$ENV_FILE"
  echo "API key dibuat. Simpan: $KEY"
else
  echo "File $ENV_FILE sudah ada, tidak diubah."
fi

echo "==> systemd dan nginx"
cp "$APP_DIR/deploy/dinail-ai.service" /etc/systemd/system/dinail-ai.service
systemctl daemon-reload
systemctl enable --now dinail-ai
systemctl restart dinail-ai
cp "$APP_DIR/deploy/nginx-dinail-ai.conf" /etc/nginx/sites-available/dinail-ai
ln -sf /etc/nginx/sites-available/dinail-ai /etc/nginx/sites-enabled/dinail-ai
rm -f /etc/nginx/sites-enabled/default
nginx -t
systemctl reload nginx

echo "==> Cek kesehatan"
for i in $(seq 1 30); do
  if curl -fs http://127.0.0.1:8000/health >/dev/null; then break; fi; sleep 2
done
curl -fs http://127.0.0.1:8000/health && echo
echo "Selesai. Uji dari luar: bash deploy/smoke_test.sh http://IP_VPS KUNCI_API foto.jpg"
