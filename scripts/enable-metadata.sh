#!/bin/bash
# Slår på låtinformation (titel, artist, album, omslag) från AirPlay.
# Bygger om den befintliga Shairport Sync med --with-metadata (samma version,
# ingen git pull), lägger in metadata-delen i konfigurationen och uppdaterar
# webbappen så att /api/nowplaying fungerar.
# Tar 20–30 minuter på en Pi 2. AirPlay är nere under själva installationen.
# Användning: ./scripts/enable-metadata.sh
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
SRC=~/shairport-sync

[ -d "$SRC" ] || { echo "Hittar inte $SRC – kör scripts/install.sh i stället."; exit 1; }

if shairport-sync -V 2>/dev/null | grep -q metadata; then
  echo "Shairport Sync har redan metadata-stöd: $(shairport-sync -V)"
else
  echo "Bygger om Shairport Sync med metadata-stöd (tar en stund)…"
  cd "$SRC"
  autoreconf -fi
  ./configure --sysconfdir=/etc --with-alsa --with-soxr --with-avahi --with-ssl=openssl \
    --with-systemd-startup --with-airplay-2 --with-metadata
  make -j2
  sudo make install
fi

# Behåll vald ljudutgång (optical eller analog)
if grep -q 'hw:CARD=Headphones' /etc/shairport-sync.conf 2>/dev/null; then MODE=analog
elif grep -q 'hw:Loopback' /etc/shairport-sync.conf 2>/dev/null; then MODE=dsp
else MODE=optical; fi
"$REPO/scripts/switch-output.sh" "$MODE"

# Webbappen med metadataläsaren
"$REPO/scripts/setup-nad-web.sh"

shairport-sync -V
sleep 3
if [ -p /tmp/shairport-sync-metadata ]; then
  echo "Metadata-pipen finns. Spela något via AirPlay och kontrollera med:"
else
  echo "Metadata-pipen syns inte än (skapas när Shairport Sync startar). Kontrollera efter en stund med:"
fi
echo "  curl -s localhost:8080/api/nowplaying"
