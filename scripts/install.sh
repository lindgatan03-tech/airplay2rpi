#!/bin/bash
# Installerar NQPTP och Shairport Sync med AirPlay 2 på Raspberry Pi OS Lite 32-bit (Trixie)
# Användning: ./scripts/install.sh [optical|analog]
#   optical  NAD T737 via Behringer UCA202 (standard)
#   analog   Geneva via Pi:ns 3,5 mm-utgång
set -euo pipefail
MODE="${1:-optical}"
[ "$MODE" = "hdmi" ] && MODE=optical
REPO="$(cd "$(dirname "$0")/.." && pwd)"

sudo apt update
sudo apt install -y --no-install-recommends build-essential git autoconf automake libtool \
  libpopt-dev libconfig-dev libasound2-dev avahi-daemon libavahi-client-dev libssl-dev \
  libsoxr-dev libplist-dev libplist-utils libsodium-dev libavutil-dev libavcodec-dev \
  libavformat-dev uuid-dev libgcrypt20-dev xxd systemd-dev alsa-utils

cd ~
[ -d nqptp ] || git clone https://github.com/mikebrady/nqptp.git
cd nqptp && git pull && autoreconf -fi && ./configure --with-systemd-startup && make && sudo make install
sudo systemctl enable --now nqptp

cd ~
[ -d shairport-sync ] || git clone https://github.com/mikebrady/shairport-sync.git
cd shairport-sync && git pull && autoreconf -fi
./configure --sysconfdir=/etc --with-alsa --with-soxr --with-avahi --with-ssl=openssl \
  --with-systemd-startup --with-airplay-2 --with-metadata
make -j2 && sudo make install

sudo install -m 0755 "$REPO/scripts/ljudinfo.sh" /usr/local/bin/ljudinfo.sh
sudo systemctl enable shairport-sync
"$REPO/scripts/switch-output.sh" "$MODE"

shairport-sync -V
echo "Klart. Starta om (sudo reboot) och kontrollera sedan med: ljudinfo.sh"
