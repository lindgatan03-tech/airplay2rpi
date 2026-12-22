#!/usr/bin/env python3
"""Webbstyrning för NAD T737. Kör: python3 app.py  (port 8080)"""
import json, os, re, threading, time
from flask import Flask, Response, jsonify, request, send_from_directory
from nadlib import NAD
import metadata
import dsp

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))

app = Flask(__name__, static_folder=os.path.join(HERE, 'static'))
nad = NAD()

STATUS_KEYS = ['Power', 'Source', 'Volume', 'Mute', 'ListeningMode', 'Dimmer']

# Inställningar som T737 (svarar som T747, MCU-V1.03) svarar på.
# step = stega med +/-, toggle = On/Off, cycle = bläddra med +/-
SETTINGS = [
    {'key': 'Bass',                 'label': 'Bas',                 'group': 'Ton',       'type': 'step', 'unit': 'dB'},
    {'key': 'Treble',               'label': 'Diskant',             'group': 'Ton',       'type': 'step', 'unit': 'dB'},
    {'key': 'ToneDefeat',           'label': 'Tone defeat',         'group': 'Ton',       'type': 'toggle'},
    {'key': 'Dolby.DRC',            'label': 'Dolby DRC',           'group': 'Ljud',      'type': 'cycle'},
    {'key': 'Level.Left',           'label': 'Vänster',             'group': 'Kanalnivå', 'type': 'step', 'unit': 'dB'},
    {'key': 'Level.Right',          'label': 'Höger',               'group': 'Kanalnivå', 'type': 'step', 'unit': 'dB'},
    {'key': 'Level.Center',         'label': 'Center',              'group': 'Kanalnivå', 'type': 'step', 'unit': 'dB'},
    {'key': 'Level.Sub',            'label': 'Subwoofer',           'group': 'Kanalnivå', 'type': 'step', 'unit': 'dB'},
    {'key': 'Speaker.Front.Config', 'label': 'Fronthögtalare',      'group': 'Högtalare', 'type': 'cycle'},
    {'key': 'Speaker.Sub',          'label': 'Subwoofer',           'group': 'Högtalare', 'type': 'cycle'},
    {'key': 'Distance.Left',        'label': 'Avstånd vänster',     'group': 'Högtalare', 'type': 'step'},
    {'key': 'Distance.Sub',         'label': 'Avstånd sub',         'group': 'Högtalare', 'type': 'step'},
    {'key': 'Sleep',                'label': 'Insomningstimer',     'group': 'Övrigt',    'type': 'cycle'},
    {'key': 'Dimmer',               'label': 'Dämpad display',      'group': 'Övrigt',    'type': 'toggle'},
]
SETTING_KEYS = {s['key']: s for s in SETTINGS}

# Bara dessa kommandon tas emot från webben
ALLOWED = [
    r'Main\.Power=(On|Off)',
    r'Main\.Mute=(On|Off)',
    r'Main\.Source=\d{1,2}',
    r'Main\.Volume[+-]',
    r'Main\.ListeningMode[+-]',
    r'Main\.Dimmer=(On|Off)',
]


def clamp_volume(v):
    return max(CONFIG['min_volume'], min(CONFIG['max_volume'], v))


@app.get('/')
def index():
    return send_from_directory(app.static_folder, 'index.html')


@app.get('/manifest.json')
def manifest():
    return send_from_directory(app.static_folder, 'manifest.json')


@app.get('/api/config')
def config():
    return jsonify(CONFIG)


# Status läses av i bakgrunden och delas ut direkt från minnet, så att
# appen svarar snabbt även när flera klienter (mobil, HA) frågar samtidigt.
_status = {'ok': False}
_status_lock = threading.Lock()
_poke = threading.Event()


def _poll_once():
    global _status
    try:
        power = nad.get('Power')
        with _status_lock:
            have_all = all(k in _status for k in STATUS_KEYS)
        if power == 'On' or not have_all:   # fullständig avläsning vid start
            st = nad.get_many(STATUS_KEYS)
            st['Power'] = power
        else:
            # I standby svarar T737 långsamt eller inte alls på övriga frågor
            with _status_lock:
                st = {k: v for k, v in _status.items() if k in STATUS_KEYS}
            st['Power'] = power
        st['ok'] = power is not None
    except Exception as e:  # kabeln urdragen e.d.
        st = {'ok': False, 'error': str(e)}
    st['t'] = time.time()
    with _status_lock:
        _status = st


def _poller():
    while True:
        _poll_once()
        _poke.wait(2.0)      # var 2:a sekund, eller direkt efter ett kommando
        _poke.clear()


@app.get('/api/status')
def status():
    with _status_lock:
        return jsonify(dict(_status))


@app.get('/api/nowplaying')
def nowplaying():
    """Låten som spelas via AirPlay just nu (från Shairport Sync)."""
    np = metadata.nowplaying()
    np['cover_url'] = f"/api/cover?v={np['cover']}" if np['cover'] else None
    return jsonify(np)


@app.get('/api/metadata-codes')
def metadata_codes():
    """Felsökning: metadatakoder från Shairport Sync och när de senast kom."""
    return jsonify(metadata.seen())


@app.get('/api/cover')
def cover():
    data, mime = metadata.cover()
    if not data:
        return Response(status=404)
    return Response(data, mimetype=mime, headers={'Cache-Control': 'max-age=86400'})


@app.get('/api/settings')
def settings():
    try:
        vals = nad.get_many([s['key'] for s in SETTINGS] + ['Model', 'Version'])
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500
    items = []
    for s in SETTINGS:
        v = vals.get(s['key'])
        if v is not None and v != 'Unknown':
            items.append({**s, 'value': v.strip()})
    return jsonify({'ok': True, 'items': items,
                    'model': vals.get('Model'), 'version': vals.get('Version')})


@app.post('/api/setting')
def setting():
    data = request.get_json(silent=True) or {}
    key, op = str(data.get('key', '')), str(data.get('op', ''))
    s = SETTING_KEYS.get(key)
    if not s or op not in ('+', '-', 'On', 'Off'):
        return jsonify({'ok': False, 'error': 'Okänd inställning'}), 400
    try:
        if op in ('On', 'Off'):
            nad.send(f'Main.{key}={op}')
            v = nad.get(key)
            if v != op:                       # tar den inte emot =, prova att växla
                nad.send(f'Main.{key}+')
                v = nad.get(key)
        else:
            nad.send(f'Main.{key}{op}')
            v = nad.get(key)
        _poke.set()
        return jsonify({'ok': True, 'value': (v or '').strip()})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@app.get('/api/dsp')
def dsp_state():
    return jsonify(dsp.state())


@app.post('/api/dsp')
def dsp_set():
    data = request.get_json(silent=True) or {}
    try:
        return jsonify(dsp.set_preset(data.get('preset')))
    except ValueError as e:
        return jsonify({'ok': False, 'error': str(e)}), 400
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


@app.post('/api/cmd')
def cmd():
    data = request.get_json(silent=True) or {}
    line = str(data.get('cmd', ''))
    if 'volume' in data:
        try:
            v = nad.set_volume(clamp_volume(int(round(float(data['volume'])))))
            _poke.set()
            return jsonify({'ok': True, 'volume': v})
        except Exception as e:
            return jsonify({'ok': False, 'error': str(e)}), 500
    if not any(re.fullmatch(p, line) for p in ALLOWED):
        return jsonify({'ok': False, 'error': 'Kommandot är inte tillåtet'}), 400
    if line == 'Main.Volume+':
        cur = nad.get('Volume')
        if cur is not None and float(cur) + CONFIG['volume_step'] > CONFIG['max_volume']:
            line = f"Main.Volume={CONFIG['max_volume']}"
    try:
        reply = nad.send(line)
        _poke.set()
        return jsonify({'ok': True, 'reply': reply})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


if __name__ == '__main__':
    threading.Thread(target=_poller, daemon=True).start()
    metadata.start()
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 8080)), threaded=True)
