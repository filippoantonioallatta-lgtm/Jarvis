#!/usr/bin/env python3
"""Liest die handelbaren EUR-Paare von Kraken (oeffentliche Schnittstelle, ohne Schluessel)."""
import os, sys, json
import requests

OUT = sys.argv[1] if len(sys.argv) > 1 else 'out'
os.makedirs(OUT, exist_ok=True)
r = requests.get('https://api.kraken.com/0/public/AssetPairs', timeout=60).json()
if r.get('error'):
    raise SystemExit(r['error'])
ALIAS = {'XBT': 'BTC', 'XDG': 'DOGE'}
pairs = []
for k, v in r['result'].items():
    ws = v.get('wsname') or ''
    if not ws.endswith('/EUR') or v.get('status', 'online') != 'online' or k.endswith('.d'):
        continue
    base = ws.split('/')[0]
    pairs.append({'pair': k, 'wsname': ws, 'base': ALIAS.get(base, base),
                  'taker': (v.get('fees') or [[0, None]])[0][1], 'maker': (v.get('fees_maker') or [[0, None]])[0][1],
                  'ordermin': v.get('ordermin'), 'costmin': v.get('costmin')})
pairs.sort(key=lambda x: x['base'])
json.dump(pairs, open(os.path.join(OUT, 'kraken_eur_pairs.json'), 'w'), indent=0)
fees = sorted({(p['maker'], p['taker']) for p in pairs})
print(len(pairs), 'EUR-Paare bei Kraken; Gebuehrenstufe 1 (Maker, Taker in %):', fees[:5])
