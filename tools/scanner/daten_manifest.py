#!/usr/bin/env python3
"""Schreibt <ordner>/MANIFEST.json: je Datei Zeilen, Zeitraum, Abstand, Luecken, Groesse und SHA-256.
Aufruf: python daten_manifest.py <ordner>     (liest alle *.csv.gz darunter; erste Spalte t = Millisekunden UTC)
"""
import os, sys, gzip, json, hashlib, datetime as dt
from collections import Counter

QUELLEN = {
    'binance': 'data.binance.vision (oeffentlich, nur lesen), geladen von .github/workflows/daten-laden.yml',
    'kraken': 'Kraken BTC/EUR aus der Datenbank (kraken_btc_eur_5m, daraus 1h), Export vom 18.12.2026 (Pruefsummen damals gegen das Manifest geprueft)',
    'jarvis_live': "Jarvis' eigene Aufzeichnung (Tabelle trading_market, BTC/EUR 5 Minuten, Kraken-Kurse), Export vom 24.12.2026; zusammengesetzt aus dem Export vom 18.12. und neuen Zeilen, 101 ueberlappende Zeilen identisch",
}


def iso(ms):
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime('%Y-%m-%d %H:%M')


def info(path):
    raw = open(path, 'rb').read()
    lines = gzip.decompress(raw).decode().splitlines()
    head = lines[0].split(',')
    ts = [int(x.split(',', 1)[0]) for x in lines[1:] if x]
    d = Counter(b - a for a, b in zip(ts, ts[1:]))
    step = d.most_common(1)[0][0] if d else None
    gaps = [b - a for a, b in zip(ts, ts[1:]) if step and b - a != step]
    return {
        'spalten': head, 'zeilen': len(ts), 'von': iso(ts[0]) if ts else None, 'bis': iso(ts[-1]) if ts else None,
        'abstand_ms': step, 'luecken': len(gaps), 'groesste_luecke_schritte': (max(gaps) // step) if gaps and step else 0,
        'sortiert_eindeutig': ts == sorted(set(ts)), 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
    }


def main(root):
    out = {'hinweis': 't = Millisekunden seit 1970 (UTC). Kerzen: t = Beginn der Kerze. Abstand und Luecken beziehen sich auf den haeufigsten Abstand.', 'dateien': {}}
    for dp, dn, fn in os.walk(root):
        dn.sort()
        for f in sorted(fn):
            if f.endswith('.csv.gz'):
                p = os.path.join(dp, f)
                rel = os.path.relpath(p, root).replace(os.sep, '/')
                e = info(p)
                e['quelle'] = QUELLEN.get(rel.split('/')[0], '')
                out['dateien'][rel] = e
    with open(os.path.join(root, 'MANIFEST.json'), 'w', encoding='utf-8') as f:
        json.dump(out, f, ensure_ascii=False, indent=1, sort_keys=True)
        f.write('\n')
    for k, v in out['dateien'].items():
        print(f"{k}: {v['zeilen']} Zeilen, {v['von']} bis {v['bis']}, Luecken {v['luecken']}, {v['bytes']} Bytes")


if __name__ == '__main__':
    main(sys.argv[1])
