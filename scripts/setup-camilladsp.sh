#!/bin/bash
# Installerar CamillaDSP (equalizer/rumskorrigering) för AirPlay-kedjan.
# Rör inte nuvarande ljudväg: efter installationen spelar allt som förut
# (bitperfekt). DSP slås på separat med: ./scripts/switch-output.sh dsp
# Användning: ./scripts/setup-camilladsp.sh
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
ASSET=camilladsp-linux-armv7.tar.gz          # Pi 2 och uppåt (32-bit, Neon)
URL="https://github.com/HEnquist/camilladsp/releases/latest/download/$ASSET"

# 1. ALSA-loopback (virtuellt ljudkort mellan Shairport Sync och CamillaDSP)
echo snd-aloop | sudo tee /etc/modules-load.d/snd-aloop.conf >/dev/null
echo 'options snd-aloop id=Loopback pcm_substreams=1' | sudo tee /etc/modprobe.d/snd-aloop.conf >/dev/null
if ! sudo modprobe snd-aloop id=Loopback pcm_substreams=1; then
  echo "Kunde inte ladda snd-aloop för kärnan $(uname -r)."
  ls /lib/modules/ | grep -qx "$(uname -r)" || echo "Modulerna för den kärnan saknas – troligen uppdaterad kärna utan omstart. Kör: sudo reboot"
  exit 1
fi
# Kortet dyker upp först en liten stund efter modprobe – vänta upp till 5 s
for i in 1 2 3 4 5 6 7 8 9 10; do aplay -l 2>/dev/null | grep -q Loopback && break; sleep 0.5; done
aplay -l | grep -q Loopback && echo "Loopback finns." || { echo "Loopback saknas – avbryter. Se: aplay -l"; exit 1; }

# 2. CamillaDSP (senaste versionen för armv7)
tmp=$(mktemp -d)
curl -fsSL "$URL" -o "$tmp/$ASSET"
tar -xzf "$tmp/$ASSET" -C "$tmp"
sudo install -m 0755 "$tmp/camilladsp" /usr/local/bin/camilladsp
rm -rf "$tmp"
camilladsp --version

# 3. Förinställningar: enhetsdelen + respektive filterdel
sudo mkdir -p /etc/camilladsp
for f in "$REPO"/config/camilladsp/[a-z]*.yml; do
  name=$(basename "$f")
  cat "$REPO/config/camilladsp/_devices.yml" "$f" | sudo tee "/etc/camilladsp/$name" >/dev/null
  camilladsp --check "/etc/camilladsp/$name" >/dev/null && echo "  $name: ok" || { echo "  $name: FEL"; exit 1; }
done
[ -e /etc/camilladsp/active.yml ] || sudo ln -s /etc/camilladsp/neutral.yml /etc/camilladsp/active.yml
# Webbappen (nad-web, samma användare) byter profil genom att peka om active.yml
sudo chown "$USER" /etc/camilladsp

# 4. Tjänsten installeras men startas inte – det gör switch-output.sh dsp
sed "s/__USER__/$USER/" "$REPO/web/camilladsp.service" | sudo tee /etc/systemd/system/camilladsp.service >/dev/null
sudo systemctl daemon-reload

echo
echo "Klart. Inget är ändrat i ljudvägen ännu."
echo "Slå på DSP:           ./scripts/switch-output.sh dsp"
echo "Tillbaka bitperfekt:  ./scripts/switch-output.sh optical"
echo "Byt förinställning:   ./scripts/dsp-preset.sh neutral|kvall|stram|klarhet|glas|mjuk|piano|varm|kombo|rum"
