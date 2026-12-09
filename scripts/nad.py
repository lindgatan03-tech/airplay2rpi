#!/usr/bin/env python3
"""Styr NAD T737 (svarar som T747) via RS232.

    nad.py on       slå på, välj Pi:ns källa, sätt startvolym
    nad.py off      stäng av, men bara om Pi:ns källa fortfarande är vald
    nad.py status   visa Power, Source, Volume och Mute
"""
import fcntl, serial, sys, time

PORT = '/dev/ttyUSB0'   # UGREEN USB-RS232 (PL2303)
SOURCE = 2              # T737:ans källa där Pi:n sitter (HDMI)
VOL = -25               # startvolym i dB när receivern slås på från standby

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

def get(key):
    for line in cmd(f'Main.{key}?').replace('\n', '\r').split('\r'):
        if line.startswith(f'Main.{key}='):
            return line.split('=', 1)[1].strip()
    return None

action = sys.argv[1] if len(sys.argv) > 1 else ''

if action == 'on':
    if get('Power') != 'On':
        cmd('Main.Mute=On')
        cmd('Main.Power=On')
        for _ in range(30):                 # vänta högst ~15 s
            time.sleep(0.5)
            if get('Power') == 'On':
                break
        time.sleep(2)
        cmd(f'Main.Source={SOURCE}')
        time.sleep(2)                       # låt HDMI synka
        step_volume(VOL)
        cmd('Main.Mute=Off')
    elif get('Source') != str(SOURCE):
        cmd('Main.Mute=On')
        cmd(f'Main.Source={SOURCE}')
        time.sleep(2)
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
