"""Seriell kommunikation med NAD T737 (svarar som T747) via RS232.

Ett fil-lås (/run/lock/nad-serial.lock) gör att webbservern och
Shairport Syncs nad.py aldrig pratar med receivern samtidigt.
"""
import fcntl, time, serial
from contextlib import contextmanager

PORT = '/dev/ttyUSB0'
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
            chunk = s.read(64).decode(errors='ignore')
            if chunk:
                buf += chunk
                if key:
                    for part in buf.replace('\n', '\r').split('\r'):
                        if part.startswith(f'Main.{key}='):
                            return part.split('=', 1)[1].strip()
                elif buf.endswith('\r'):
                    break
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
