#!/usr/bin/env bash
# Redeploy Mentor AI on the VPS. Run as a user with sudo rights.
set -euo pipefail

APP_DIR=${APP_DIR:-/opt/mentor-ai}
WEB_DIR=${WEB_DIR:-/var/www/mentor}

cd "$APP_DIR"
git pull --ff-only
"$APP_DIR/.venv/bin/pip" install -q -r requirements.txt

cd "$APP_DIR/frontend"
npm ci --silent
npm run build

sudo rsync -a --delete "$APP_DIR/frontend/dist/" "$WEB_DIR/"
sudo chown -R www-data:www-data "$WEB_DIR"

sudo systemctl restart mentor-api
sleep 3
curl -fsS http://127.0.0.1:8000/health >/dev/null && echo "deploy ok"
