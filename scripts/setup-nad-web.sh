#!/bin/bash
# Installerar webbstyrningen för NAD T737 på port 8080.
# Användning: ./scripts/setup-nad-web.sh
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"

sudo apt install -y python3-flask python3-serial
sudo usermod -aG dialout "$USER"

# Behåll egna källnamn om config.json redan finns
sudo mkdir -p /opt/nad-web/static
[ -f /opt/nad-web/config.json ] || sudo install -m 0644 "$REPO/web/config.json" /opt/nad-web/config.json
sudo install -m 0644 "$REPO/web/app.py" "$REPO/web/nadlib.py" "$REPO/web/metadata.py" "$REPO/web/dsp.py" /opt/nad-web/
sudo install -m 0644 "$REPO/web/static/"* /opt/nad-web/static/

# Låsfilen delas av webbservern och nad.py (Shairport Sync)
echo 'f /run/lock/nad-serial.lock 0666 root root -' | sudo tee /etc/tmpfiles.d/nad-serial.conf >/dev/null
sudo systemd-tmpfiles --create /etc/tmpfiles.d/nad-serial.conf
[ -f "$REPO/scripts/nad.py" ] && sudo install -m 0755 "$REPO/scripts/nad.py" /usr/local/bin/nad.py

sed "s/__USER__/$USER/" "$REPO/web/nad-web.service" | sudo tee /etc/systemd/system/nad-web.service >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable --now nad-web
sudo systemctl restart nad-web

sleep 2
systemctl is-active nad-web >/dev/null && echo "Webbstyrningen körs:" || { echo "Startade inte – se: journalctl -u nad-web -n 30"; exit 1; }
echo "  http://$(hostname).local:8080"
echo "  http://$(hostname -I | awk '{print $1}'):8080"
