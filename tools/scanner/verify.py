#!/usr/bin/env python3
"""Gegenprobe zum Scanner-Test: Daten plausibel? Stimmt die schnelle (vektorisierte) Simulation
mit einer einfachen Schleife Trade fuer Trade ueberein? Aufruf: python verify.py <binance_1h.npz> <ordner>"""
import sys, os, json, subprocess
import numpy as np, pandas as pd, talib

SRC, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
Z = np.load(SRC)
syms, off = [str(s) for s in Z['syms']], Z['off']
rep = {}

# 1) Datenpruefung
i = syms.index('BTCUSDT')
a, b = off[i], off[i + 1]
t, c = Z['t'][a:b].astype(np.int64), Z['c'][a:b]
rep['btc'] = dict(von=str(pd.to_datetime(t[0] * 3600, unit='s')), bis=str(pd.to_datetime(t[-1] * 3600, unit='s')),
                  schluss_erster=float(c[0]), schluss_letzter=float(c[-1]), kerzen=int(len(t)),
                  luecken_ueber_1h=int((np.diff(t) > 1).sum()))
years = {}
for k in range(len(syms)):
    tt = Z['t'][off[k]:off[k + 1]].astype(np.int64)
    for y in np.unique(pd.to_datetime(tt[::24] * 3600, unit='s').year):
        years[int(y)] = years.get(int(y), 0) + 1
rep['symbole_je_jahr'] = years
rep['symbole_mit_aktuellen_daten_nov_2026'] = int(sum(
    Z['t'][off[k + 1] - 1] >= pd.Timestamp('2026-11-25').value // 3_600_000_000_000 for k in range(len(syms))))

# 2) Teilmenge fuer die Gegenrechnung: BTC + 24 zufaellige Symbole
rng = np.random.default_rng(3)
pick = sorted(set([i] + list(rng.choice(len(syms), 24, replace=False))))
cols = {k: [] for k in ('t', 'o', 'h', 'l', 'c', 'qv', 'tbq')}
names, offs = [], [0]
for k in pick:
    names.append(syms[k])
    for key in cols:
        cols[key].append(Z[key][off[k]:off[k + 1]])
    offs.append(offs[-1] + off[k + 1] - off[k])
np.savez(os.path.join(OUT, 'teil.npz'), syms=np.array(names), off=np.array(offs), **{k: np.concatenate(v) for k, v in cols.items()})
subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), 'backtest.py'), os.path.join(OUT, 'teil.npz'),
                os.path.join(OUT, 'teil'), 'krypto'], check=True)
sc = pd.read_csv(os.path.join(OUT, 'teil', 'scorecard.csv')).set_index('signal')

# 3) Unabhaengige Schleifen-Rechnung fuer zwei Signale
SPLIT = pd.Timestamp('2024-01-01').value // 3_600_000_000_000
CS = 0.005
res = {'Vergleich: Ausbruch 20h ohne Filter': {'lern': [], 'test': []}, 'Kerze engulfing nach Abverkauf': {'lern': [], 'test': []}}
for k in range(len(names)):
    s, e_ = offs[k], offs[k + 1]
    t = cols['t'][k].astype(np.int64)
    o, h, l, c, q = (cols[x][k].astype(np.float64) for x in ('o', 'h', 'l', 'c', 'qv'))
    n = len(c)
    atr = talib.ATR(h, l, c, 14)
    rsi = talib.RSI(c, 14)
    e20, e200 = talib.EMA(c, 20), talib.EMA(c, 200)
    eng = talib.CDLENGULFING(o, h, l, c)
    day = t // 24
    dsum = pd.Series(q).groupby(day).sum()
    liqd = dsum.rolling(30, min_periods=10).median().shift(1)
    liq = liqd.reindex(day).to_numpy()
    for i in range(199, n - 1):
        if not (liq[i] >= 5e6 and np.isfinite(atr[i]) and atr[i] > 0 and np.isfinite(e200[i])):
            continue
        sigs = []
        if c[i] > h[i - 20:i].max():
            sigs.append('Vergleich: Ausbruch 20h ohne Filter')
        if eng[i] > 0 and c[i - 1] < e20[i - 1] and rsi[i - 1] < 40:
            sigs.append('Kerze engulfing nach Abverkauf')
        if not sigs:
            continue
        e = i + 1
        if e + 23 >= n or t[e + 23] - t[e] > 30:
            continue
        P = o[e]
        sd = 2.0 * atr[i]
        stop, hh, X = P - sd, P, None
        for j in range(24):
            bar = e + j
            if l[bar] <= stop:
                X = o[bar] if o[bar] < stop else stop
                break
            hh = max(hh, h[bar])
            stop = max(stop, hh - sd)
        if X is None:
            X = c[e + 23]
        r = X * (1 - CS) / (P * (1 + CS)) - 1
        for sname in sigs:
            res[sname]['lern' if t[e] < SPLIT else 'test'].append(r)

cmp = {}
for sname, d in res.items():
    row = sc.loc[sname]
    cmp[sname] = {}
    for per in ('lern', 'test'):
        r = np.array(d[per])
        cmp[sname][per] = dict(schleife_n=int(len(r)), schleife_netto=round(float(r.mean() * 100), 4) if len(r) else None,
                               schleife_treffer=round(float((r > 0).mean() * 100), 2) if len(r) else None,
                               motor_n=int(row[f'{per}_n']), motor_netto=round(float(row[f'{per}_netto']), 4),
                               motor_treffer=round(float(row[f'{per}_treffer']), 2))
rep['gegenrechnung'] = cmp
json.dump(rep, open(os.path.join(OUT, 'gegenprobe.json'), 'w'), indent=1)
print(json.dumps(rep, indent=1))
