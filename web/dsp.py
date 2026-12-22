"""Ljudprofiler i CamillaDSP för webbappen och Home Assistant.

Förinställningarna ligger i /etc/camilladsp/<namn>.yml (byggs av
scripts/setup-camilladsp.sh). Den aktiva är länken active.yml. Byte:
länken pekas om och CamillaDSP läser om filen via sin websocket
(localhost:1234, kommandot "Reload"). Ingen omstart och inget sudo behövs,
eftersom setup-skriptet ger användaren skrivrätt i katalogen.
Valet ligger kvar efter omstart, eftersom tjänsten startar med active.yml.
"""
import base64, json, os, re, socket, struct, subprocess

DIR = '/etc/camilladsp'
ACTIVE = os.path.join(DIR, 'active.yml')
WS_HOST, WS_PORT = '127.0.0.1', 1234
# Ordning i appen; okända förinställningar hamnar sist i bokstavsordning
ORDER = ['varm', 'neutral', 'kvall', 'piano', 'mjuk', 'glas', 'klarhet', 'stram', 'kombo', 'rum']
# Visas inte i appen/HA (rum är tom tills en mätning är gjord). Visas ändå om den är aktiv.
HIDDEN = {'rum'}


def _title(path):
    try:
        with open(path, encoding='utf-8') as f:
            for line in f:
                m = re.match(r'title:\s*(.+?)\s*$', line)
                if m:
                    return m.group(1).strip('"\'')
    except OSError:
        pass
    return None


def presets():
    """[{'name': 'varm', 'title': 'Varm'}, …] i appens ordning."""
    if not os.path.isdir(DIR):
        return []
    names = [f[:-4] for f in os.listdir(DIR)
             if f.endswith('.yml') and f != 'active.yml' and not f.startswith('_')]
    cur = current()
    names = [n for n in names if n not in HIDDEN or n == cur]
    names.sort(key=lambda n: (ORDER.index(n) if n in ORDER else len(ORDER), n))
    return [{'name': n, 'title': _title(os.path.join(DIR, n + '.yml')) or n} for n in names]


def current():
    try:
        target = os.readlink(ACTIVE)
    except OSError:
        return None
    return os.path.basename(target)[:-4] if target.endswith('.yml') else None


def running():
    try:
        r = subprocess.run(['systemctl', 'is-active', 'camilladsp'],
                           capture_output=True, text=True, timeout=5)
        return r.stdout.strip() == 'active'
    except Exception:
        return False


def state():
    p = presets()
    cur = current()
    title = next((x['title'] for x in p if x['name'] == cur), cur)
    return {'ok': True, 'installed': bool(p), 'running': running(),
            'preset': cur, 'title': title, 'presets': p}


def _ws_command(cmd, timeout=3.0):
    """Skicka ett kommando till CamillaDSP:s websocket och returnera svaret (dict)."""
    s = socket.create_connection((WS_HOST, WS_PORT), timeout=timeout)
    try:
        key = base64.b64encode(os.urandom(16)).decode()
        s.sendall((f'GET / HTTP/1.1\r\nHost: {WS_HOST}:{WS_PORT}\r\n'
                   'Upgrade: websocket\r\nConnection: Upgrade\r\n'
                   f'Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n').encode())
        head = b''
        while b'\r\n\r\n' not in head:
            chunk = s.recv(1024)
            if not chunk:
                raise ConnectionError('websocket stängdes vid uppkoppling')
            head += chunk
        if b' 101 ' not in head.split(b'\r\n', 1)[0]:
            raise ConnectionError('websocket svarade inte med 101')
        rest = head.split(b'\r\n\r\n', 1)[1]

        payload = json.dumps(cmd).encode()
        mask = os.urandom(4)
        hdr = bytes([0x81])
        n = len(payload)
        if n < 126:
            hdr += bytes([0x80 | n])
        else:
            hdr += bytes([0x80 | 126]) + struct.pack('>H', n)
        s.sendall(hdr + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

        buf = rest

        def need(k):
            nonlocal buf
            while len(buf) < k:
                chunk = s.recv(4096)
                if not chunk:
                    raise ConnectionError('websocket stängdes innan svaret kom')
                buf += chunk
            out, buf = buf[:k], buf[k:]
            return out

        while True:
            b0, b1 = need(2)
            n = b1 & 0x7F
            if n == 126:
                n = struct.unpack('>H', need(2))[0]
            elif n == 127:
                n = struct.unpack('>Q', need(8))[0]
            if b1 & 0x80:
                need(4)
            data = need(n)
            if b0 & 0x0F == 1:                      # textram = svaret
                try:                                # stäng snyggt (annars varnar CamillaDSP i loggen)
                    s.sendall(bytes([0x88, 0x80]) + os.urandom(4))
                except OSError:
                    pass
                return json.loads(data.decode())
    finally:
        s.close()


def set_preset(name_or_title):
    """Byt förinställning. Tar namnet (varm) eller titeln (Varm)."""
    p = presets()
    want = str(name_or_title or '').strip()
    hit = next((x for x in p if want in (x['name'], x['title'])), None)
    if not hit:
        raise ValueError('Okänd ljudprofil')
    target = os.path.join(DIR, hit['name'] + '.yml')
    tmp = ACTIVE + '.tmp'
    if os.path.lexists(tmp):
        os.remove(tmp)
    os.symlink(target, tmp)
    os.replace(tmp, ACTIVE)          # atomiskt byte av länken
    if running():
        reply = _ws_command('Reload')
        res = (reply.get('Reload') or {}).get('result')
        if res != 'Ok':
            raise RuntimeError(f'CamillaDSP tog inte emot profilen: {reply}')
    return state()
