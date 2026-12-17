"""Seriell kommunikation med NAD T737 (svarar som T747) via RS232.

Ett fil-lås (/run/lock/nad-serial.lock) gör att webbservern och
Shairport Syncs nad.py aldrig pratar med receivern samtidigt.
"""
import fcntl, time, serial
from contextlib import contextmanager

PORT = '/dev/ttyUSB0'
# T737/T747 svarar inte på Main.Volume=<värde>, bara på Volume+ och Volume-
ABSOLUTE_VOLUME = False
LOCK = '/run/lock/nad-serial.lock'


@contextmanager
def _locked():
    with open(LOCK, 'a') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


class NAD:
    def __init__(self, port=PORT):
        self.port = port

    def _open(self):
        return serial.Serial(self.port, 115200, timeout=0.15)

    def _exchange(self, s, line, key=None, wait=0.6):
        """Skicka en rad och läs svaret. Med key returneras värdet för Main.<key>."""
        s.reset_input_buffer()
        s.write(f'\r{line}\r'.encode())
        deadline = time.monotonic() + wait
        buf = ''
        while time.monotonic() < deadline:
            # Läs det som har kommit (minst 1 byte). read(64) väntade alltid hela
            # timeouten (0,15 s) eftersom svaren är kortare än 64 byte, vilket
            # gjorde varje fråga och varje volymsteg onödigt långsamt.
            chunk = s.read(max(1, s.in_waiting)).decode(errors='ignore')
            if chunk:
                buf += chunk
                if key:
                    # Bara hela rader (avslutade med CR). Annars kan en halv rad
                    # tolkas, t.ex. "Main.Volume=-3" av "Main.Volume=-35".
                    lines = buf.replace('\n', '\r').split('\r')[:-1]
                    for part in lines:
                        if part.startswith(f'Main.{key}='):
                            return part.split('=', 1)[1].strip()
                elif buf.strip() and buf.endswith('\r'):
                    break                  # hel svarsrad (inte bara inledande \r)
        return None if key else buf.strip()

    def get(self, key):
        with _locked(), self._open() as s:
            return self._exchange(s, f'Main.{key}?', key)

    def get_many(self, keys):
        out = {}
        with _locked(), self._open() as s:
            for k in keys:
                out[k] = self._exchange(s, f'Main.{k}?', k)
        return out

    def send(self, line):
        """Skicka ett kommando, t.ex. 'Main.Power=On' eller 'Main.Volume+'."""
        with _locked(), self._open() as s:
            return self._exchange(s, line, wait=0.4)

    def set_volume(self, target, max_steps=90):
        """Sätt volymen i dB. Provar först Main.Volume=<värde>; om receivern
        inte följer med stegas den dit med Main.Volume+ / Main.Volume-."""
        def parse(v):
            try:
                return float(v)
            except (TypeError, ValueError):
                return None

        with _locked(), self._open() as s:
            cur = parse(self._exchange(s, 'Main.Volume?', 'Volume'))
            for form in ((f'{target:.0f}', f'{target:.1f}') if ABSOLUTE_VOLUME else ()):
                self._exchange(s, f'Main.Volume={form}', wait=0.4)
                cur = parse(self._exchange(s, 'Main.Volume?', 'Volume'))
                if cur is not None and abs(cur - target) < 0.5:
                    return cur
            for _ in range(max_steps):
                if cur is None or abs(cur - target) < 0.5:
                    break
                step = '+' if cur < target else '-'
                new = parse(self._exchange(s, f'Main.Volume{step}', 'Volume'))
                if new is None:
                    new = parse(self._exchange(s, 'Main.Volume?', 'Volume'))
                if new is None or new == cur:      # receivern rör sig inte längre
                    break
                if (step == '+' and new > target) or (step == '-' and new < target):
                    break                          # gå inte förbi målet
                cur = new
            return cur

