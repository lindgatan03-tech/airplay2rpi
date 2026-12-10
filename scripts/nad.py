#!/usr/bin/env python3
"""Styr NAD T737 (svarar som T747) via RS232.

    nad.py on       slå på, välj Pi:ns källa, sätt startvolym
    nad.py off      stäng av, men bara om Pi:ns källa fortfarande är vald
    nad.py status   visa Power, Source, Volume och Mute
"""
import fcntl, json, serial, sys, time

PORT = '/dev/ttyUSB0'   # UGREEN USB-RS232 (PL2303)

# Inställningar hämtas från webbens config.json (samma fil som TV-automatiken)
try:
    CFG = json.load(open('/opt/nad-web/config.json', encoding='utf-8'))
except (OSError, ValueError):
    CFG = {}
SOURCE = int(CFG.get('airplay_source', 2))          # T737:ans källa för Pi:n
VOL = CFG.get('airplay_volume', -24)                # dB vid start/byte till AirPlay
MODE = CFG.get('airplay_listening_mode', 'Stereo')  # None = rör inte läget
TV_PRIORITY = CFG.get('tv_priority', True)          # TV på = AirPlay rör inte NAD:en


def tv_is_on():
    """Läs TV-läget som CEC-tjänsten skriver. Gammal eller saknad fil = okänt."""
    try:
        st = json.load(open('/run/nad-tv-state.json'))
        return st.get('tv') == 'on' and time.time() - st.get('t', 0) < 30
    except (OSError, ValueError):
        return False

# Samma lås som webbservern, så att de aldrig pratar med receivern samtidigt
_lock = open('/run/lock/nad-serial.lock', 'a')
fcntl.flock(_lock, fcntl.LOCK_EX)

s = serial.Serial(PORT, 115200, timeout=1)

def cmd(c, wait=0.3):
    s.reset_input_buffer()
    s.write(f'\r{c}\r'.encode())
    time.sleep(wait)
    return s.read(200).decode(errors='ignore')

def step_volume(target, max_steps=90):
    """T737 tar inte emot Main.Volume=<värde>, så stega med +/-."""
    cur = get('Volume')
    for _ in range(max_steps):
        try:
            cur_f = float(cur)
        except (TypeError, ValueError):
            return
        if abs(cur_f - target) < 0.5:
            return
        step = '+' if cur_f < target else '-'
        cmd(f'Main.Volume{step}', wait=0.15)
        new = get('Volume')
        if new == cur:
            return
        cur = new

def set_mode(want):
    if not want or (get('ListeningMode') or '').lower() == want.lower():
        return
    cmd(f'Main.ListeningMode={want}')
    for _ in range(12):
        if (get('ListeningMode') or '').lower() == want.lower():
            return
        cmd('Main.ListeningMode+', wait=0.7)

def get(key):
    for line in cmd(f'Main.{key}?').replace('\n', '\r').split('\r'):
        if line.startswith(f'Main.{key}='):
            return line.split('=', 1)[1].strip()
    return None

action = sys.argv[1] if len(sys.argv) > 1 else ''

if action == 'on' and TV_PRIORITY and tv_is_on():
    print('TV:n är på, AirPlay lämnar NAD:en ifred', file=sys.stderr)
    sys.exit(0)

if action == 'on':
    was_on = get('Power') == 'On'
    if was_on and get('Source') == str(SOURCE):
        sys.exit(0)                         # redan på AirPlay, rör inget
    cmd('Main.Mute=On')
    if not was_on:
        cmd('Main.Power=On')
        for _ in range(30):                 # vänta högst ~15 s
            time.sleep(0.5)
            if get('Power') == 'On':
                break
        time.sleep(2)
    for _ in range(10):                     # T737 ignorerar ibland källbyte direkt efter start
        cmd(f'Main.Source={SOURCE}')
        time.sleep(1.5)
        if get('Source') == str(SOURCE):
            break
    set_mode(MODE)
    if VOL is not None:
        step_volume(float(VOL))
    cmd('Main.Mute=Off')
elif action == 'off':
    if get('Power') == 'On' and get('Source') == str(SOURCE):
        cmd('Main.Power=Off')
elif action == 'status':
    for k in ('Model', 'Power', 'Source', 'Volume', 'Mute'):
        print(f'{k}: {get(k)}')
else:
    print(__doc__)
    sys.exit(1)
