#!/bin/bash
# Installerar CEC-tjänsten: NAD slås på/av i takt med TV:n.
# Kräver att Pi:n sitter direkt i TV:n via HDMI och att webbstyrningen är installerad.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"

[ -e /dev/cec0 ] || { echo "Hittar inte /dev/cec0"; exit 1; }
[ -d /opt/nad-web ] || { echo "Kör ./scripts/setup-nad-web.sh först"; exit 1; }

sudo apt install -y v4l-utils
sudo install -m 0644 "$REPO/web/cec_watch.py" "$REPO/web/nadlib.py" /opt/nad-web/
# Lägg till tv_source i befintlig config.json om den saknas
sudo python3 - <<'PY'
import json
p = '/opt/nad-web/config.json'
c = json.load(open(p, encoding='utf-8'))
c.setdefault('tv_source', 1); c.setdefault('tv_poll_seconds', 5)
json.dump(c, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=2)
PY
sudo install -m 0644 "$REPO/web/nad-cec.service" /etc/systemd/system/nad-cec.service
sudo systemctl daemon-reload
sudo systemctl enable --now nad-cec
sudo systemctl restart nad-cec
sleep 8
journalctl -u nad-cec -n 5 --no-pager
