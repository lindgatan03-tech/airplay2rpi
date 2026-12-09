#!/usr/bin/env python3
"""Webbstyrning för NAD T737. Kör: python3 app.py  (port 8080)"""
import json, os, re
from flask import Flask, jsonify, request, send_from_directory
from nadlib import NAD

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = json.load(open(os.path.join(HERE, 'config.json'), encoding='utf-8'))

app = Flask(__name__, static_folder=os.path.join(HERE, 'static'))
nad = NAD()

STATUS_KEYS = ['Power', 'Source', 'Volume', 'Mute', 'ListeningMode', 'Dimmer']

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


@app.get('/api/status')
def status():
    try:
        st = nad.get_many(STATUS_KEYS)
        st['ok'] = st.get('Power') is not None
    except Exception as e:  # kabeln urdragen e.d.
        st = {'ok': False, 'error': str(e)}
    return jsonify(st)


@app.post('/api/cmd')
def cmd():
    data = request.get_json(silent=True) or {}
    line = str(data.get('cmd', ''))
    if 'volume' in data:
        try:
            v = nad.set_volume(clamp_volume(int(round(float(data['volume'])))))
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
        return jsonify({'ok': True, 'reply': nad.send(line)})
    except Exception as e:
        return jsonify({'ok': False, 'error': str(e)}), 500


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 8080)), threaded=False)
