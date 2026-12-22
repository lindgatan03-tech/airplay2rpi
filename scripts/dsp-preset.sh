#!/bin/bash
# Byter CamillaDSP-förinställning: ./scripts/dsp-preset.sh neutral|kvall|stram|klarhet|glas|mjuk|piano|varm|kombo|rum
set -euo pipefail
name="${1:-}"
f="/etc/camilladsp/$name.yml"
[ -n "$name" ] && [ -f "$f" ] || { echo "Användning: $0 $(ls /etc/camilladsp | grep -v active | sed 's/\.yml$//' | paste -sd'|')"; exit 1; }
camilladsp --check "$f" >/dev/null
sudo ln -sfn "$f" /etc/camilladsp/active.yml
if systemctl is-active --quiet camilladsp; then
  sudo systemctl restart camilladsp     # ca 1 s tystnad
fi
echo "Förinställning: $name"
