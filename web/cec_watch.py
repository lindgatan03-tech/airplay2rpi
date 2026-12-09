#!/usr/bin/env python3
"""Följ TV:ns ström via HDMI-CEC och styr NAD T737 därefter.

TV:n slås på  -> NAD på, källa tv_source
TV:n stängs av -> NAD av, men bara om tv_source fortfarande är vald
"""
import glob, json, os, re, subprocess, time
from nadlib import NAD

HERE = os.path.dirname(os.path.abspath(__file__))
CFG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))
TV_SOURCE = str(CFG.get('tv_source', 1))
POLL = int(CFG.get('tv_poll_seconds', 5))
DEV = '/dev/cec0'

nad = NAD()


def log(msg):
    print(msg, flush=True)


def phys_addr():
    try:
        r = subprocess.run(['cec-ctl', '-d', DEV], capture_output=True, text=True, timeout=10)
    except subprocess.TimeoutExpired:
        return None
    m = re.search(r'Physical Address\s*:\s*(\S+)', r.stdout)
    return m.group(1) if m else None


def reprobe_hdmi():
    """Be DRM-drivern läsa in TV:n (EDID) igen. Efter lång djup standby
    missar Pi:n ibland att TV:n vaknat, och CEC-adressen fastnar på f.f.f.f."""
    for st in glob.glob('/sys/class/drm/card*-HDMI-A-1/status'):
        try:
            with open(st, 'w') as f:
                f.write('detect')
        except OSError:
            pass


def register():
    if phys_addr() in (None, 'f.f.f.f'):
        reprobe_hdmi()
        time.sleep(2)
    subprocess.run(['cec-ctl', '-d', DEV, '--playback', '--osd-name', 'airplay2rpi'],
                   capture_output=True, timeout=10)


def tv_power():
    """'on', 'standby', 'to-on', 'to-standby' eller None om TV:n inte svarar."""
    try:
        r = subprocess.run(['cec-ctl', '-d', DEV, '--to', '0', '--give-device-power-status'],
                           capture_output=True, text=True, timeout=10)
    except subprocess.TimeoutExpired:
        return None
    m = re.search(r'pwr-state:\s*(\S+)', r.stdout)
    return m.group(1) if m else None


def nad_on():
    if nad.get('Power') != 'On':
        nad.send('Main.Power=On')
        for _ in range(30):
            time.sleep(0.5)
            if nad.get('Power') == 'On':
                break
        time.sleep(2)
    # Precis efter uppstart ignorerar T737 ibland källbytet och
    # hamnar på senast använda källa. Försök tills den bekräftar.
    src = nad.get('Source')
    for _ in range(10):
        if src == TV_SOURCE:
            break
        nad.send(f'Main.Source={TV_SOURCE}')
        time.sleep(1.5)
        src = nad.get('Source')
    log(f'TV på -> NAD på, källa {src} (önskad {TV_SOURCE})')


def nad_off():
    if nad.get('Power') == 'On' and nad.get('Source') == TV_SOURCE:
        nad.send('Main.Power=Off')
        log('TV av -> NAD av')
    else:
        log('TV av -> NAD lämnas (annan källa vald)')


def main():
    register()
    state, pending, misses = None, None, 0
    while True:
        p = tv_power()
        if p is None:
            misses += 1
            if misses % 3 == 0:      # registreringen kan ha tappats, t.ex. efter omkoppling
                register()
        else:
            misses = 0
        # En Samsung i djup standby svarar ofta inte alls på CEC:
        # två missade svar i rad räknas därför som avstängd.
        if p is not None or misses >= 2:
            now = 'on' if p in ('on', 'to-on') else 'off'
            # kräv två lika avläsningar i rad innan vi agerar
            if now != state and now == pending:
                try:
                    if state is None:
                        log(f'Start: TV är {now}')   # agera inte vid uppstart
                    elif now == 'on':
                        nad_on()
                    else:
                        nad_off()
                    state = now
                except Exception as e:
                    log(f'Fel mot NAD: {e}')
            pending = now
        if p != getattr(main, 'last', 'x'):
            log(f'TV svarar: {p}')
            main.last = p
        time.sleep(POLL)


if __name__ == '__main__':
    main()
