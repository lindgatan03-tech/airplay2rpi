#!/bin/bash
# Diagnostics for the AirPlay chain. Run while music is playing to see the active format.
# Usage: ljudinfo.sh   (ASCII only, so it survives copy/paste in Terminal)
echo "== SYSTEM =="
grep PRETTY_NAME /etc/os-release
uname -a
uptime
free -h | head -2
vcgencmd measure_temp 2>/dev/null
echo "Power (0x0 = OK, 0x50000 = undervoltage earlier): $(vcgencmd get_throttled 2>/dev/null)"
echo; echo "== BOOT AUDIO =="
grep -hE "^[^#]*(audio|dtoverlay|dtparam)" /boot/firmware/config.txt /boot/config.txt 2>/dev/null
echo; echo "== USB =="
lsusb
echo; echo "== SOUND CARDS =="
cat /proc/asound/cards
aplay -l
echo; echo "== DAC CAPABILITIES (UCA202) =="
cat /proc/asound/CODEC/stream0 2>/dev/null | sed -n '/Playback/,/Capture/p' || echo "CODEC not found"
echo; echo "== MIXER =="
amixer -c CODEC 2>/dev/null || echo "CODEC not found"
echo; echo "== NOW PLAYING (expect S16_LE, rate: 44100) =="
cat /proc/asound/CODEC/pcm0p/sub0/hw_params 2>/dev/null
echo; echo "== SHAIRPORT-SYNC =="
shairport-sync -V
systemctl is-active shairport-sync
grep -vE '^\s*//|^\s*$' /etc/shairport-sync.conf
