#!/usr/bin/env python3
"""Laedt Tageskerzen der S&P-500- und DAX-Werte (Yahoo Finance, um Splits/Dividenden bereinigt).
Ergebnis: <out>/stocks_1d.npz. Nur fuer den Papier-Test."""
import os, sys, json, time, io
import numpy as np, pandas as pd, requests, yfinance as yf

OUT = sys.argv[1] if len(sys.argv) > 1 else 'out'
os.makedirs(OUT, exist_ok=True)
t0 = time.time()
try:
    sp = pd.read_csv(io.StringIO(requests.get(
        'https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv', timeout=60).text))
    us = sorted(set(str(s).replace('.', '-') for s in sp['Symbol']))
except Exception as e:
    print('S&P-500-Liste nicht geladen:', e)
    us = []
de = ['ADS', 'AIR', 'ALV', 'BAS', 'BAYN', 'BEI', 'BMW', 'BNR', 'CBK', 'CON', 'DTG', 'DBK', 'DB1', 'DHL', 'DTE', 'EOAN',
      'FRE', 'FME', 'G1A', 'HNR1', 'HEI', 'HEN3', 'IFX', 'MBG', 'MRK', 'MTX', 'MUV2', 'P911', 'PAH3', 'QIA', 'RHM',
      'RWE', 'SAP', 'SRT3', 'SIE', 'ENR', 'SHL', 'SY1', 'VOW3', 'VNA', 'ZAL', '1COV']
tick = us + [d + '.DE' for d in de]
print(len(us), 'US-Werte,', len(de), 'deutsche Werte', flush=True)

frames = {}
for i in range(0, len(tick), 40):
    chunk = tick[i:i + 40]
    d = None
    for attempt in range(4):
        try:
            d = yf.download(chunk, start='2014-01-01', interval='1d', auto_adjust=True, group_by='ticker',
                            threads=True, progress=False)
            if d is not None and len(d):
                break
        except Exception as e:
            print('  Fehler, neuer Versuch:', e, flush=True)
        time.sleep(15 * (attempt + 1))
    if d is None or not len(d):
        continue
    for t in chunk:
        try:
            x = d[t][['Open', 'High', 'Low', 'Close', 'Volume']].dropna()
        except Exception:
            continue
        x = x[(x['Open'] > 0) & (x['Close'] > 0)]
        if len(x) > 250:
            frames[t] = x
    print(f'  {min(i + 40, len(tick))}/{len(tick)} abgefragt, {len(frames)} mit Daten ({time.time() - t0:.0f}s)', flush=True)
    time.sleep(1)

names, offs = [], [0]
cols = {k: [] for k in ('d', 'o', 'h', 'l', 'c', 'v')}
for t, x in frames.items():
    days = (pd.to_datetime(x.index).tz_localize(None).normalize() - pd.Timestamp('1970-01-01')).days.to_numpy()
    names.append(t)
    cols['d'].append(days.astype(np.int32))
    for k, f in zip('ohlcv', ('Open', 'High', 'Low', 'Close', 'Volume')):
        cols[k].append(x[f].to_numpy(np.float64).astype(np.float32 if k != 'v' else np.float64))
    offs.append(offs[-1] + len(x))
if names:
    np.savez_compressed(os.path.join(OUT, 'stocks_1d.npz'), syms=np.array(names), off=np.array(offs, np.int64),
                        **{k: np.concatenate(v) for k, v in cols.items()})
meta = {'quelle': 'Yahoo Finance (yfinance), auto_adjust', 'werte': len(names), 'zeilen': int(offs[-1]),
        'fehlend': sorted(set(tick) - set(names))[:80], 'sekunden': round(time.time() - t0)}
json.dump(meta, open(os.path.join(OUT, 'stocks_meta.json'), 'w'), indent=1)
print({k: v for k, v in meta.items() if k != 'fehlend'}, 'fehlend:', len(set(tick) - set(names)), flush=True)
