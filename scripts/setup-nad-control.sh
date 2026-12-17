#!/bin/bash
# Installerar RS232-styrningen av NAD T737 och aktiverar optiska läget (UCA202).
# Användning: ./scripts/setup-nad-control.sh
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"

[ -e /dev/ttyUSB0 ] || { echo "Hittar inte /dev/ttyUSB0 – är USB-RS232-kabeln ansluten?"; exit 1; }

sudo apt install -y python3-serial
sudo install -m 0755 "$REPO/scripts/nad.py" /usr/local/bin/nad.py
sudo usermod -aG dialout shairport-sync
sudo usermod -aG dialout "$USER"
sudo install -m 0644 "$REPO/config/shairport-sync.optical.conf" /etc/shairport-sync.conf
sudo systemctl restart shairport-sync

echo
sudo -u shairport-sync /usr/local/bin/nad.py status
echo
echo "Klart. Receivern slås nu på och byter till källa 2 när du spelar via AirPlay,"
echo "och stängs av 5 minuter efter sista låten."
