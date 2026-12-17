"""Läser låtinformation (metadata) från Shairport Sync.

Shairport Sync skriver metadata som XML-poster till en named pipe när
metadata är påslaget i /etc/shairport-sync.conf:

    <item><type>636f7265</type><code>6d696e6d</code><length>13</length>
    <data encoding="base64">SG90ZWwgQ2FsaWZvcm5pYQ==</data></item>

type/code är fyra ASCII-tecken i hex (t.ex. core/minm = titel).
Den här modulen läser pipen i en egen tråd och håller aktuellt läge i minnet.
"""
import base64, hashlib, json, os, re, threading, time

PIPE = os.environ.get('SHAIRPORT_METADATA_PIPE', '/tmp/shairport-sync-metadata')
# Läget sparas här så att en omstart av webbappen mitt i en låt inte tappar det.
# /tmp töms vid omstart av Pi:n, vilket är rätt: då spelas inget.
SAVE = os.environ.get('NOWPLAYING_SAVE', '/tmp/nad-web-nowplaying')
SAVE_MAX_AGE = 15 * 60
RATE = 44100          # RTP-tidsstämplar räknas i ljudramar à 44,1 kHz

ITEM_RE = re.compile(
    rb'<item><type>([0-9a-f]{8})</type><code>([0-9a-f]{8})</code>'
    rb'<length>(\d+)</length>(?:\s*<data encoding="base64">\s*(.*?)\s*</data>)?\s*</item>',
    re.S)

_lock = threading.Lock()
_state = {
    'state': 'stopped',      # playing | paused | stopped
    'title': None, 'artist': None, 'album': None, 'genre': None,
    'client': None,          # namnet på telefonen/datorn som spelar
    'cover': None,           # sha1 av omslaget, None om det saknas
    'started': None,         # tid då uppspelningen började
    'updated': None,
}
_progress = None             # (position_s, duration_s, mottaget_tid)
_cover = (None, None)        # (bytes, mime)
_length = None               # låtlängd i sekunder från core/astm
_seen = {}                   # senast sedda koder, för felsökning
_track_id = None             # core/mper för låten som spelas
_new_id = None               # core/mper i det metadatablock som håller på att komma
_estimated = False           # True = positionen räknas från låtbytet, inte från prgr

TEXT_CODES = {
    'minm': 'title',
    'asar': 'artist',
    'asal': 'album',
    'asgn': 'genre',
    'snam': 'client',
}


def _hex4(h):
    return bytes.fromhex(h.decode()).decode('ascii', 'replace')


def _mime(data):
    if data[:3] == b'\xff\xd8\xff':
        return 'image/jpeg'
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return 'image/png'
    return 'application/octet-stream'


def _handle(typ, code, data):
    global _progress, _cover, _length, _track_id, _new_id, _estimated
    now = time.time()
    with _lock:
        _state['updated'] = now
        _seen[f'{typ}/{code}'] = round(now)
        if typ == 'core' and code in TEXT_CODES or typ == 'ssnc' and code == 'snam':
            _state[TEXT_CODES[code]] = data.decode('utf-8', 'replace').strip() or None
        elif typ == 'core' and code == 'mper':
            _new_id = data.hex()
        elif typ == 'ssnc' and code == 'mden':
            # Metadatablocket klart. Ny låt (annat mper) = börja räkna från noll.
            # AirPlay 2 från iPhone skickar sällan prgr, så positionen uppskattas
            # från låtbytet; spolning inne i en låt syns inte.
            key = _new_id or _state['title']
            if _state['state'] == 'stopped' and _state['title']:
                # Metadata kommer bara under en aktiv AirPlay-session, t.ex. när
                # webbappen startats om mitt i uppspelningen och pbeg redan gått.
                _state['state'] = 'playing'
                _state['started'] = now
            if key and key != _track_id:
                _track_id = key
                _progress = (0.0, _length or 0.0, now)   # ersätts om prgr kommer
                _estimated = True
        elif typ == 'core' and code == 'astm':
            # Låtlängd i millisekunder (DAAP songtime), skickas även med AirPlay 2
            if len(data) == 4:
                ms = int.from_bytes(data, 'big')
                _length = ms / 1000 if ms else None
        elif typ == 'ssnc' and code == 'mdst':
            # Ny låt: töm fälten så att gammal artist/album inte blir kvar
            for k in ('title', 'artist', 'album', 'genre'):
                _state[k] = None
            _length = None
            _new_id = None
        elif typ == 'ssnc' and code in ('pbeg', 'prsm'):
            if _state['state'] == 'stopped':
                _state['started'] = now
            _state['state'] = 'playing'
            if _progress:
                _progress = (_position_locked(now), _progress[1], now)
        elif typ == 'ssnc' and code == 'pfls':
            if _state['state'] == 'playing':
                _progress = (_position_locked(now), _progress[1], now) if _progress else None
                _state['state'] = 'paused'
        elif typ == 'ssnc' and code == 'pend':
            _state.update(state='stopped', title=None, artist=None, album=None,
                          genre=None, client=None, cover=None, started=None)
            _progress = None
            _length = None
            _track_id = _new_id = None
            _estimated = False
            _cover = (None, None)
        elif typ == 'ssnc' and code == 'prgr':
            # "start/aktuell/slut" i RTP-ramar
            try:
                start, cur, end = (int(x) for x in data.decode().split('/'))
                _progress = ((cur - start) % 2**32 / RATE,
                             (end - start) % 2**32 / RATE, now)
                _estimated = False
            except ValueError:
                pass
        elif typ == 'ssnc' and code == 'PICT':
            if data:
                _cover = (data, _mime(data))
                _state['cover'] = hashlib.sha1(data).hexdigest()[:12]
            else:
                _cover = (None, None)
                _state['cover'] = None
        if code in ('mden', 'pbeg', 'prsm', 'pfls', 'pend', 'prgr', 'PICT'):
            _save_locked()


def _save_locked():
    """Skriver läget till disk (anropas med _lock hållet)."""
    try:
        data = {'state': _state, 'progress': _progress, 'length': _length,
                'track_id': _track_id, 'estimated': _estimated, 'saved': time.time()}
        tmp = SAVE + '.json.tmp'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(data, f)
        os.replace(tmp, SAVE + '.json')
        if _cover[0]:
            with open(SAVE + '.cover', 'wb') as f:
                f.write(_cover[0])
        elif os.path.exists(SAVE + '.cover'):
            os.remove(SAVE + '.cover')
    except OSError:
        pass


def _load():
    """Läser in sparat läge vid start, om det är färskt och något spelade."""
    global _progress, _length, _track_id, _estimated, _cover
    try:
        with open(SAVE + '.json', encoding='utf-8') as f:
            data = json.load(f)
        if time.time() - data.get('saved', 0) > SAVE_MAX_AGE or data['state'].get('state') == 'stopped':
            return
        with _lock:
            _state.update(data['state'])
            _progress = tuple(data['progress']) if data.get('progress') else None
            _length = data.get('length')
            _track_id = data.get('track_id')
            _estimated = data.get('estimated', False)
            if os.path.exists(SAVE + '.cover'):
                with open(SAVE + '.cover', 'rb') as f:
                    c = f.read()
                _cover = (c, _mime(c))
    except (OSError, ValueError, KeyError, TypeError):
        pass


def _position_locked(now):
    pos, dur, t = _progress
    if _state['state'] == 'playing':
        pos += now - t
    return min(pos, dur) if dur else pos


def _reader():
    buf = b''
    while True:
        if not os.path.exists(PIPE):
            time.sleep(5)        # Shairport Sync skapar pipen när den startar
            continue
        try:
            with open(PIPE, 'rb', buffering=0) as f:
                while True:
                    chunk = f.read(65536)
                    if not chunk:
                        break    # skrivaren stängde – öppna igen
                    buf += chunk
                    end = 0
                    for m in ITEM_RE.finditer(buf):
                        end = m.end()
                        try:
                            data = base64.b64decode(m.group(4)) if m.group(4) else b''
                            _handle(_hex4(m.group(1)), _hex4(m.group(2)), data)
                        except Exception:
                            pass
                    buf = buf[end:]
                    if len(buf) > 4_000_000:   # skräp utan avslut – börja om
                        buf = b''
        except OSError:
            time.sleep(5)


def start():
    _load()
    threading.Thread(target=_reader, daemon=True, name='metadata').start()


def nowplaying():
    now = time.time()
    with _lock:
        out = dict(_state)
        if _progress:
            dur = _progress[1] or _length or 0.0
            _p = (_progress[0], dur, _progress[2])
            pos, _d, t = _p
            if _state['state'] == 'playing':
                pos += now - t
            out['position'] = round(min(pos, dur) if dur else pos, 1)
            out['duration'] = round(dur, 1) if dur else None
            out['position_estimated'] = _estimated
        else:
            # Utan prgr vet vi längden men inte var i låten vi är
            out['position'] = None
            out['duration'] = round(_length, 1) if _length else None
    out['playing'] = out['state'] == 'playing'
    out['pipe'] = os.path.exists(PIPE)
    return out


def seen():
    """Vilka metadatakoder som har kommit och när (felsökning)."""
    with _lock:
        return dict(sorted(_seen.items()))


def cover():
    with _lock:
        return _cover
