#!/usr/bin/env python3
"""Schreibt <ordner>/MANIFEST.json: je Datei Zeilen, Zeitraum, Takt, Luecken, leere Felder, Groesse und SHA-256.
Aufruf: python daten_manifest.py <ordner>     (liest alle *.csv.gz darunter; erste Spalte t = Millisekunden UTC)

Takt = mittlerer Abstand (Median, auf Sekunden gerundet). Eine Luecke ist ein Abstand ab 1,5 Takten; 'fehlend' zaehlt die
fehlenden Takte. 'abseits_raster' zaehlt Zeilen, die mehr als 1 s neben dem Raster (ab 1970 in Schritten des Takts) liegen.
"""
import os, sys, gzip, json, hashlib, datetime as dt

QUELLEN = {
    'binance': 'data.binance.vision (oeffentlich, nur lesen), geladen von .github/workflows/daten-laden.yml',
    'kraken': 'Kraken EUR-Paare aus der Jarvis-Datenbank (BTC/EUR: kraken_btc_eur_5m, daraus 1h; Coins: trading_candles, 5-Minuten-Kerzen zu Stunden zusammengesetzt), Export vom 18.12.2026 (Pruefsummen damals gegen das Manifest geprueft)',
    'jarvis_live': "Jarvis' eigene Aufzeichnung (Tabelle trading_market, BTC/EUR 5 Minuten, Kraken-Kurse), Export vom 24.12.2026; zusammengesetzt aus dem Export vom 18.12. und neuen Zeilen, 101 ueberlappende Zeilen identisch",
}


def iso(ms):
    return dt.datetime.fromtimestamp(ms / 1000, dt.timezone.utc).strftime('%Y-%m-%d %H:%M')


def info(path):
    raw = open(path, 'rb').read()
    lines = gzip.decompress(raw).decode().splitlines()
    head = lines[0].split(',')
    rows = [x.split(',') for x in lines[1:] if x]
    ts = [int(r[0]) for r in rows]
    diffs = sorted(b - a for a, b in zip(ts, ts[1:]))
    step = max(1000, int(round(diffs[len(diffs) // 2] / 1000)) * 1000) if diffs else None
    fehl = [round((b - a) / step) - 1 for a, b in zip(ts, ts[1:]) if step and b - a > 1.5 * step]
    leer = {h: sum(1 for r in rows if i >= len(r) or r[i] == '') for i, h in enumerate(head[1:], 1)}
    return {
        'spalten': head, 'zeilen': len(ts), 'von': iso(ts[0]) if ts else None, 'bis': iso(ts[-1]) if ts else None,
        'takt_ms': step, 'luecken': len(fehl), 'fehlend': sum(fehl), 'groesste_luecke_fehlend': max(fehl) if fehl else 0,
        'abseits_raster': sum(1 for t in ts if step and abs((t + step // 2) % step - step // 2) > 1000),
        'leere_felder': {k: v for k, v in leer.items() if v},
        'sortiert_eindeutig': ts == sorted(set(ts)), 'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(),
    }


def main(root):
    out = {'hinweis': 't = Millisekunden seit 1970 (UTC). Kerzen: t = Beginn der Kerze. Takt, Luecken und Raster: siehe Kopf von daten_manifest.py.', 'dateien': {}}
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
        print(f"{k}: {v['zeilen']} Zeilen, {v['von']} bis {v['bis']}, Luecken {v['luecken']} (fehlend {v['fehlend']}, groesste {v['groesste_luecke_fehlend']}), neben Raster {v['abseits_raster']}, leer {v['leere_felder'] or '-'}")


if __name__ == '__main__':
    main(sys.argv[1])
