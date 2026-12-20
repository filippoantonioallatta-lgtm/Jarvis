#!/usr/bin/env python3
"""Muster-Gedaechtnis aus der Kursgeschichte: Statistik je Muster (BTC, Stundenkerzen).
Muster = Richtung der letzten 4 Stunden (U/D/F, relativ zur Schwankung der letzten 48 Std.),
Lage zum 48-Std.-Durchschnitt (T+/T-), Volumen ueber 1,5-fachem Schnitt (V+/V0).
Ergebnis je Beobachtung: Kauf zur naechsten Eroeffnung, Stop 2 %, Ziel 4 %, spaetestens 24 Std., Kosten 0,5 % je Seite.
Aufruf: python muster_hist.py <binance_1h.npz> <ausgabe.json> [Kosten je Seite, Standard 0.005]"""
import sys, json
import numpy as np, pandas as pd
Z = np.load(sys.argv[1])
syms = [str(s) for s in Z['syms']]
i = syms.index('BTCUSDT'); a, b = Z['off'][i], Z['off'][i + 1]
H = pd.DataFrame({'h': Z['t'][a:b].astype(np.int64), 'o': Z['o'][a:b].astype(float), 'c': Z['c'][a:b].astype(float), 'v': Z['qv'][a:b].astype(float)})
COST, STOP, TAKE = (float(sys.argv[3]) if len(sys.argv) > 3 else 0.005), 0.02, 0.04
h, c, o, v = H.h.to_numpy(), H.c.to_numpy(), H.o.to_numpy(), H.v.to_numpy()
n = len(c); r = np.r_[np.nan, c[1:] / c[:-1] - 1]
stats = {}
for k_i in range(49, n - 25):
    if h[k_i] - h[k_i - 48] != 48:
        continue
    w = r[k_i - 47:k_i + 1]; sd = np.sqrt(np.mean(w * w)) or 1e-9
    k = ''.join('U' if x > 0.3 else 'D' if x < -0.3 else 'F' for x in r[k_i - 3:k_i + 1] / sd)
    k += '|T+' if c[k_i] > c[k_i - 47:k_i + 1].mean() else '|T-'
    k += '|V+' if v[k_i] > 1.5 * v[k_i - 47:k_i].mean() else '|V0'
    P = o[k_i + 1]; X = None
    for j in range(k_i + 1, k_i + 25):
        if h[j] - h[k_i] > 30:
            break
        q = c[j] / P - 1
        if q <= -STOP or q >= TAKE:
            X = c[j]; break
    if X is None:
        X = c[min(k_i + 24, n - 1)]
    res = X * (1 - COST) / (P * (1 + COST)) - 1
    s = stats.setdefault(k, [0, 0, 0.0, 0.0])
    s[0] += 1; s[1] += int(res > 0); s[2] += res; s[3] += res * res
json.dump({'quelle': 'Binance BTCUSDT 1h', 'kosten_je_seite': COST, 'von': str(pd.to_datetime(h[0] * 3600, unit='s')), 'bis': str(pd.to_datetime(h[-1] * 3600, unit='s')), 'muster': stats}, open(sys.argv[2], 'w'))
print(len(stats), 'Muster,', sum(x[0] for x in stats.values()), 'Beobachtungen')
