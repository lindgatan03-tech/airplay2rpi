#!/bin/bash
# Byter ljudutgång: ./scripts/switch-output.sh optical|analog|dsp
#   optical  NAD T737 via Behringer UCA202 (optiskt). Pi:ns inbyggda ljud stängs av.
#   analog   Geneva via Pi:ns 3,5 mm-utgång. Pi:ns inbyggda ljud slås på.
#   dsp      Som optical, men via CamillaDSP (equalizer/rumskorrigering).
#            Kräver scripts/setup-camilladsp.sh först.
# "hdmi" accepteras som gammalt namn för optical.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
CONFIG_TXT=/boot/firmware/config.txt
[ -f "$CONFIG_TXT" ] || CONFIG_TXT=/boot/config.txt
REBOOT=no

# Sätter dtparam=audio=on|off i config.txt. Ändringen kräver omstart.
set_onboard_audio() {
  local want="$1"
  if grep -qE "^dtparam=audio=$want\b" "$CONFIG_TXT"; then
    return
  fi
  if grep -qE '^dtparam=audio=' "$CONFIG_TXT"; then
    sudo sed -i -E "s/^dtparam=audio=.*/dtparam=audio=$want/" "$CONFIG_TXT"
  else
    echo "dtparam=audio=$want" | sudo tee -a "$CONFIG_TXT" >/dev/null
  fi
  REBOOT=yes
}

MODE="${1:-}"
[ "$MODE" = "hdmi" ] && MODE=optical

# CamillaDSP håller UCA202 öppen – stoppa den i alla lägen utom dsp
if [ "$MODE" != dsp ] && systemctl list-unit-files camilladsp.service >/dev/null 2>&1; then
  sudo systemctl disable --now camilladsp 2>/dev/null || true
fi

case "$MODE" in
  dsp)
    [ -x /usr/local/bin/camilladsp ] || { echo "CamillaDSP saknas – kör scripts/setup-camilladsp.sh först."; exit 1; }
    sudo install -m 0644 "$REPO/config/shairport-sync.dsp.conf" /etc/shairport-sync.conf
    set_onboard_audio off
    amixer -q -c CODEC sset PCM 100% unmute 2>/dev/null && sudo alsactl store || true
    sudo systemctl enable --now camilladsp
    ;;
  optical)
    sudo install -m 0644 "$REPO/config/shairport-sync.optical.conf" /etc/shairport-sync.conf
    set_onboard_audio off
    if aplay -l 2>/dev/null | grep -q CODEC; then
      amixer -q -c CODEC sset PCM 100% unmute && sudo alsactl store
    else
      echo "OBS: UCA202 (CODEC) hittas inte – är den ansluten via USB?"
    fi
    ;;
  analog)
    sudo install -m 0644 "$REPO/config/shairport-sync.analog.conf" /etc/shairport-sync.conf
    set_onboard_audio on
    if aplay -l 2>/dev/null | grep -q Headphones; then
      amixer -q -c Headphones sset PCM 0dB && sudo alsactl store
    fi
    ;;
  *)
    echo "Användning: $0 optical|analog|dsp"
    exit 1
    ;;
esac

sudo systemctl restart shairport-sync 2>/dev/null || true
echo "Ljudutgång: $MODE"
if [ "$REBOOT" = yes ]; then
  echo "config.txt ändrades – starta om (sudo reboot) för att ändringen ska gälla."
  if [ "$MODE" = analog ]; then
    echo "Kör sedan: amixer -c Headphones sset PCM 0dB && sudo alsactl store"
  fi
fi
exit 0
