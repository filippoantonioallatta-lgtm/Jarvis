#!/usr/bin/env python3
"""Papier-Test 20.12.2026: Verbesserungen fuer Depot B (Trendregel BTC ueber dem 200-Tage-Schnitt).

Vorab festgelegt (vor dem Rechnen):
  Basis B0   : BTC halten, solange der Tagesschluss ueber dem 200-Tage-Schnitt liegt, sonst Euro (= Depot B heute).
  Variante V1: BTC und ETH je zur Haelfte, jede Haelfte mit ihrer eigenen 200-Tage-Regel (zwei getrennte Halb-Depots).
  Variante V2: wie B0, aber Einsatz an die Schwankung angepasst: Anteil = min(1, 50 % / Schwankung der letzten 30 Tage,
               aufs Jahr gerechnet). Umschichten nur bei mehr als 10 Prozentpunkten Abweichung.
  Variante V3: V1 und V2 zusammen.
  Kosten je Seite 0,35 % (wie Jarvis), Gegenprobe mit 0,9 %. Entscheidung zum Tagesschluss (UTC), wirkt ab dem Folgetag.
  Zeitraum 01.08.2021 bis 30.11.2026, Teilzeitraeume 2021-08..2022, 2023..2024, 2025..2026-11.
  Bestanden, wenn bei 0,35 % UND bei 0,9 % Kosten: Sharpe hoeher als B0 im Gesamtzeitraum, Sharpe mindestens so hoch
  wie B0 in mindestens 2 von 3 Teilzeitraeumen, und groesster Rueckgang nicht groesser als bei B0.
  Unter bestandenen Varianten zaehlt dann die hoehere Gesamtrendite.
  Info (kein Kriterium): Block-Bootstrap (30 Tage, 2000 Ziehungen) der Sharpe-Differenz zu B0.
Aufruf: python trend2.py <binance_1h.npz> <ausgabeordner>
"""
import sys, os, json
import numpy as np, pandas as pd

SRC, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
START, END = pd.Timestamp('2021-08-01'), pd.Timestamp('2026-12-01')
PARTS = [('2021-08..2022', '2021-08-01', '2023-01-01'), ('2023..2024', '2023-01-01', '2025-01-01'), ('2025..2026-11', '2025-01-01', '2026-12-01')]

Z = np.load(SRC)
syms, off = [str(s) for s in Z['syms']], Z['off']
def daily(sym):
    i = syms.index(sym); a, b = off[i], off[i + 1]
    df = pd.DataFrame({'d': Z['t'][a:b].astype(np.int64) // 24, 'c': Z['c'][a:b].astype(float)})
    g = df.groupby('d').agg(c=('c', 'last'), n=('c', 'size'))
    g = g[g.n >= 20]
    return pd.Series(g.c.to_numpy(), index=pd.to_datetime(g.index.to_numpy() * 86400, unit='s'))
C = pd.DataFrame({'BTC': daily('BTCUSDT'), 'ETH': daily('ETHUSDT')}).dropna()
print('Tageskerzen', C.index[0].date(), '->', C.index[-1].date(), len(C), flush=True)

def sleeve(close, cs, tv=None, band=0.10):
    """Ein Halb- oder Voll-Depot: Anteil im Coin nach Regel, Rest Euro. Gibt Tageswerte ab START zurueck."""
    r = close.pct_change().fillna(0.0)
    up = close > close.rolling(200).mean()
    vol = np.log(close).diff().rolling(30).std() * np.sqrt(365)
    tgt = up.astype(float) if tv is None else pd.Series(np.where(up, np.minimum(1.0, tv / vol), 0.0), index=close.index)
    coin, cash, eq, trades = 0.0, 1.0, [], 0
    dates = close.index[(close.index >= START) & (close.index < END)]
    for d in dates:
        coin *= 1 + r[d]                                   # Tagesrendite mit dem Bestand vom Vortag
        tot = coin + cash; w = coin / tot if tot > 0 else 0.0; t = float(tgt[d]) if np.isfinite(tgt[d]) else 0.0
        if (t == 0.0 and w > 0) or (t > 0 and w == 0) or (t > 0 and abs(t - w) > band):
            dv = abs(t - w) * tot; fee = dv * cs
            tot -= fee; coin, cash = t * tot, (1 - t) * tot; trades += 1
        eq.append(coin + cash)
    return pd.Series(eq, index=dates), trades

def strat(name, cs):
    if name == 'BTC halten':  return (C.BTC[(C.index >= START) & (C.index < END)] / C.BTC[C.index >= START].iloc[0]) * (1 - cs), 1
    if name == 'ETH halten':  return (C.ETH[(C.index >= START) & (C.index < END)] / C.ETH[C.index >= START].iloc[0]) * (1 - cs), 1
    if name == 'B0':  return sleeve(C.BTC, cs)
    if name == 'ETH 200':  return sleeve(C.ETH, cs)
    if name == 'V1':
        a, ta = sleeve(C.BTC, cs); b, tb = sleeve(C.ETH, cs); return 0.5 * a + 0.5 * b, ta + tb
    if name == 'V2':  return sleeve(C.BTC, cs, tv=0.5)
    if name == 'V3':
        a, ta = sleeve(C.BTC, cs, tv=0.5); b, tb = sleeve(C.ETH, cs, tv=0.5); return 0.5 * a + 0.5 * b, ta + tb
    raise KeyError(name)

def stats(eq):
    r = eq.pct_change().fillna(eq.iloc[0] - 1)
    sh = float(r.mean() / r.std() * np.sqrt(365)) if r.std() > 0 else 0.0
    dd = float((1 - eq / eq.cummax()).max() * 100)
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    return dict(rendite=float((eq.iloc[-1] / 1.0 - 1) * 100), jahr=float(((eq.iloc[-1]) ** (1 / yrs) - 1) * 100), sharpe=sh, max_rueckgang=dd)

def part_stats(eq):
    out = {}
    for lab, a, b in PARTS:
        e = eq[(eq.index >= a) & (eq.index < b)]; prev = eq[eq.index < a]
        base = prev.iloc[-1] if len(prev) else 1.0
        r = pd.concat([pd.Series([base]), e.reset_index(drop=True)]).pct_change().dropna()
        out[lab] = dict(rendite=float((e.iloc[-1] / base - 1) * 100), sharpe=float(r.mean() / r.std() * np.sqrt(365)) if r.std() > 0 else 0.0,
                        max_rueckgang=float((1 - e / e.cummax()).max() * 100))
    return out

def boot(eq_v, eq_b, n=2000, blk=30, seed=1):
    rv, rb = eq_v.pct_change().dropna().to_numpy(), eq_b.pct_change().dropna().to_numpy()
    L = len(rv); rng = np.random.default_rng(seed); diffs = []
    sh = lambda x: x.mean() / x.std() * np.sqrt(365) if x.std() > 0 else 0.0
    for _ in range(n):
        idx = np.concatenate([np.arange(s, s + blk) % L for s in rng.integers(0, L, L // blk + 1)])[:L]
        diffs.append(sh(rv[idx]) - sh(rb[idx]))
    d = np.array(diffs); return dict(p05=float(np.percentile(d, 5)), median=float(np.median(d)), anteil_besser=float((d > 0).mean()))

RES = {}
for cs in (0.0035, 0.009):
    key = f'kosten_{cs * 100:.2f}'
    RES[key] = {}
    curves = {}
    for nm in ('BTC halten', 'ETH halten', 'B0', 'ETH 200', 'V1', 'V2', 'V3'):
        eq, tr = strat(nm, cs); curves[nm] = eq
        RES[key][nm] = dict(stats(eq), trades=tr, teil=part_stats(eq))
    for nm in ('V1', 'V2', 'V3'):
        RES[key][nm]['bootstrap_sharpe_diff'] = boot(curves[nm], curves['B0'])
    for nm, v in RES[key].items():
        print(f"{key} {nm:10s} Rendite {v['rendite']:8.1f} %  p.a. {v['jahr']:6.1f} %  Sharpe {v['sharpe']:5.2f}  MaxRueck {v['max_rueckgang']:5.1f} %  Trades {v['trades']:4d}  | "
              + ' | '.join(f"{p}: {t['rendite']:7.1f} % S {t['sharpe']:5.2f}" for p, t in v['teil'].items()), flush=True)

def passed(nm):
    ok = True
    for key in RES:
        v, b = RES[key][nm], RES[key]['B0']
        parts = sum(1 for p in v['teil'] if v['teil'][p]['sharpe'] >= b['teil'][p]['sharpe'])
        ok &= v['sharpe'] > b['sharpe'] and parts >= 2 and v['max_rueckgang'] <= b['max_rueckgang']
    return bool(ok)
RES['bestanden'] = {nm: passed(nm) for nm in ('V1', 'V2', 'V3')}
print('Bestanden:', RES['bestanden'], flush=True)
json.dump(RES, open(os.path.join(OUT, 'trend2.json'), 'w'), indent=1)
