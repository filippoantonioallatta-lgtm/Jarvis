#!/usr/bin/env python3
"""Papier-Test 21.12.2026: Short-Seite fuer Depot B (nur Paper).

Vorab festgelegt (vor dem Rechnen):
  Basis V3 : Depot B seit v8. Je halb BTC und ETH; jede Haelfte long mit Anteil min(1, 50 % / Schwankung 30 Tage),
             solange der Tagesschluss ueber dem 200-Tage-Schnitt liegt, sonst Euro. Umschichten ab 10 Prozentpunkten.
  S1       : wie V3, aber unter dem 200-Tage-Schnitt short mit demselben Anteil (Terminkontrakt, 1-fach, kein Hebel).
  S2       : wie S1, short aber nur, wenn zusaetzlich der 200-Tage-Schnitt selbst faellt (niedriger als vor 20 Tagen).
  Short-Kosten: dieselben Handelskosten je Seite wie long, dazu Finanzierung (Funding) der Binance-Perpetuals:
             Shorts erhalten positive und zahlen negative Funding-Raten. Fehlende Funding-Monate zaehlen als 0.
  Kosten je Seite 0,35 % und 0,9 %. Entscheidung zum Tagesschluss (UTC), wirkt ab dem Folgetag.
  Zeitraum 01.08.2021 bis 30.11.2026, Teilzeitraeume 2021-08..2022, 2023..2024, 2025..2026-11.
  Bestanden, wenn bei beiden Kostenstufen: Sharpe hoeher als V3, Sharpe mindestens so hoch wie V3 in mindestens
  2 von 3 Teilzeitraeumen, groesster Rueckgang hoechstens 5 Prozentpunkte groesser als bei V3; und bei 0,35 %
  eine hoehere Gesamtrendite als V3.
  Info (kein Kriterium): Block-Bootstrap der Sharpe-Differenz; groesste Gegenbewegung (Tageshoch) in einer Short-Phase.
Daten: data.binance.vision (Spot-Tageskerzen BTCUSDT/ETHUSDT, Funding-Raten USDT-M-Perpetuals), werden hier geladen.
Aufruf: python short_test.py <ausgabeordner>
"""
import io, os, sys, json, time, zipfile
import numpy as np, pandas as pd, requests

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
BASE = 'https://data.binance.vision/data/'
START, END = pd.Timestamp('2021-08-01'), pd.Timestamp('2026-12-01')
PARTS = [('2021-08..2022', '2021-08-01', '2023-01-01'), ('2023..2024', '2023-01-01', '2025-01-01'), ('2025..2026-11', '2025-01-01', '2026-12-01')]
MONTHS = [f'{y}-{m:02d}' for y in range(2020, 2027) for m in range(1, 13) if '2020-01' <= f'{y}-{m:02d}' <= '2026-11']
S = requests.Session()

def zcsv(url):
    for k in range(5):
        try:
            r = S.get(url, timeout=60)
            if r.status_code == 404: return None
            r.raise_for_status()
            z = zipfile.ZipFile(io.BytesIO(r.content)); return z.read(z.namelist()[0]).decode()
        except Exception as e:
            if k == 4: print('Fehler', url, e, flush=True); return None
            time.sleep(2 + 3 * k)

def klines(sym):
    rows = []
    for m in MONTHS:
        t = zcsv(f'{BASE}spot/monthly/klines/{sym}/1d/{sym}-1d-{m}.zip')
        if not t: continue
        for line in t.strip().splitlines():
            p = line.split(',')
            if not p[0].isdigit(): continue
            ts = int(p[0]); ts = ts // 1000 if ts > 10**14 else ts            # ab 2025 Mikrosekunden
            rows.append((ts, float(p[2]), float(p[4])))
    df = pd.DataFrame(rows, columns=['t', 'h', 'c']).drop_duplicates('t').sort_values('t')
    return df.set_index(pd.to_datetime(df.t, unit='ms').dt.normalize())[['h', 'c']]

def funding(sym):
    rows, have = [], 0
    for m in MONTHS:
        t = zcsv(f'{BASE}futures/um/monthly/fundingRate/{sym}/{sym}-fundingRate-{m}.zip')
        if not t: continue
        have += 1
        for line in t.strip().splitlines():
            p = line.split(',')
            if not p[0].isdigit(): continue
            rows.append((int(p[0]), float(p[-1])))
    df = pd.DataFrame(rows, columns=['t', 'f'])
    s = df.groupby(pd.to_datetime(df.t, unit='ms').dt.normalize()).f.sum() if len(df) else pd.Series(dtype=float)
    return s, have

D = {}
for c, sym in (('BTC', 'BTCUSDT'), ('ETH', 'ETHUSDT')):
    k = klines(sym); f, have = funding(sym)
    D[c] = dict(k=k, f=f.reindex(k.index).fillna(0.0), have=have)
    print(c, 'Tageskerzen', k.index[0].date(), '->', k.index[-1].date(), len(k), '| Funding-Monate', have, 'von', len(MONTHS),
          '| Funding Summe 2021-08..2026-11:', round(float(D[c]['f'][(k.index >= START) & (k.index < END)].sum()) * 100, 1), '%', flush=True)

def sleeve(c, cs, mode, use_funding=True, tv=0.5, band=0.10):
    k, f = D[c]['k'], D[c]['f']; close, high = k.c, k.h
    r = close.pct_change().fillna(0.0)
    sma = close.rolling(200).mean(); up = close > sma; falling = sma < sma.shift(20)
    vol = np.log(close).diff().rolling(30).std() * np.sqrt(365); size = np.minimum(1.0, tv / vol)
    if mode == 'V3': tgt = np.where(up, size, 0.0)
    elif mode == 'S1': tgt = np.where(up, size, -size)
    elif mode == 'S2': tgt = np.where(up, size, np.where(falling, -size, 0.0))
    tgt = pd.Series(tgt, index=close.index)
    E, C, eq, trades, mae, entry = 0.0, 1.0, [], 0, 0.0, None
    dates = close.index[(close.index >= START) & (close.index < END)]
    for d in dates:
        if E < 0:
            if use_funding: C += -E * f[d]                      # Short erhaelt positive Funding-Raten
            if entry: mae = max(mae, high[d] / entry - 1)
        E *= 1 + r[d]
        tot = C + E; w = E / tot if tot > 0 else 0.0; t = float(tgt[d]) if np.isfinite(tgt[d]) else 0.0
        flip = (t == 0.0 and w != 0) or (t != 0 and w == 0) or (np.sign(t) != np.sign(w) and w != 0) or (t != 0 and abs(t - w) > band)
        if flip:
            fee = abs(t - w) * tot * cs; tot -= fee; E, C = t * tot, (1 - t) * tot; trades += 1
            if t < 0 and (w >= 0): entry = close[d]
            if t >= 0: entry = None
        eq.append(C + E)
    return pd.Series(eq, index=dates), trades, mae

def strat(name, cs, fund=True):
    a, ta, ma = sleeve('BTC', cs, name, fund); b, tb, mb = sleeve('ETH', cs, name, fund)
    return 0.5 * a + 0.5 * b, ta + tb, max(ma, mb)

def stats(eq):
    r = eq.pct_change().fillna(eq.iloc[0] - 1)
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    return dict(rendite=float((eq.iloc[-1] - 1) * 100), jahr=float((max(eq.iloc[-1], 1e-9) ** (1 / yrs) - 1) * 100),
                sharpe=float(r.mean() / r.std() * np.sqrt(365)) if r.std() > 0 else 0.0, max_rueckgang=float((1 - eq / eq.cummax()).max() * 100))

def part_stats(eq):
    out = {}
    for lab, a, b in PARTS:
        e = eq[(eq.index >= a) & (eq.index < b)]; prev = eq[eq.index < a]; base = prev.iloc[-1] if len(prev) else 1.0
        r = pd.concat([pd.Series([base]), e.reset_index(drop=True)]).pct_change().dropna()
        out[lab] = dict(rendite=float((e.iloc[-1] / base - 1) * 100), sharpe=float(r.mean() / r.std() * np.sqrt(365)) if r.std() > 0 else 0.0,
                        max_rueckgang=float((1 - e / e.cummax()).max() * 100))
    return out

def boot(a, b, n=2000, blk=30, seed=1):
    ra, rb = a.pct_change().dropna().to_numpy(), b.pct_change().dropna().to_numpy(); L = len(ra); rng = np.random.default_rng(seed)
    sh = lambda x: x.mean() / x.std() * np.sqrt(365) if x.std() > 0 else 0.0; d = []
    for _ in range(n):
        idx = np.concatenate([np.arange(s, s + blk) % L for s in rng.integers(0, L, L // blk + 1)])[:L]; d.append(sh(ra[idx]) - sh(rb[idx]))
    d = np.array(d); return dict(p05=float(np.percentile(d, 5)), median=float(np.median(d)), anteil_besser=float((d > 0).mean()))

RES = {'funding_monate': {c: D[c]['have'] for c in D}}
for cs in (0.0035, 0.009):
    key = f'kosten_{cs * 100:.2f}'; RES[key] = {}; curves = {}
    for nm in ('V3', 'S1', 'S2'):
        eq, tr, mae = strat(nm, cs); curves[nm] = eq
        RES[key][nm] = dict(stats(eq), trades=tr, groesste_gegenbewegung_short_prozent=round(mae * 100, 1), teil=part_stats(eq))
    for nm in ('S1', 'S2'):
        RES[key][nm]['bootstrap_sharpe_diff'] = boot(curves[nm], curves['V3'])
        eq0, _, _ = strat(nm, cs, fund=False); RES[key][nm]['ohne_funding'] = stats(eq0)
    for nm, v in RES[key].items():
        print(f"{key} {nm:3s} Rendite {v['rendite']:8.1f} %  p.a. {v['jahr']:6.1f} %  Sharpe {v['sharpe']:5.2f}  MaxRueck {v['max_rueckgang']:5.1f} %  "
              f"Trades {v['trades']:4d}  Gegenbew. {v['groesste_gegenbewegung_short_prozent']:5.1f} % | "
              + ' | '.join(f"{p}: {t['rendite']:7.1f} % S {t['sharpe']:5.2f} DD {t['max_rueckgang']:4.1f}" for p, t in v['teil'].items())
              + (f" | ohne Funding {v['ohne_funding']['rendite']:.1f} %" if 'ohne_funding' in v else '')
              + (f" | Bootstrap besser {v['bootstrap_sharpe_diff']['anteil_besser']:.2f}" if 'bootstrap_sharpe_diff' in v else ''), flush=True)

def passed(nm):
    ok = True
    for key in ('kosten_0.35', 'kosten_0.90'):
        v, b = RES[key][nm], RES[key]['V3']
        parts = sum(1 for p in v['teil'] if v['teil'][p]['sharpe'] >= b['teil'][p]['sharpe'])
        ok &= v['sharpe'] > b['sharpe'] and parts >= 2 and v['max_rueckgang'] <= b['max_rueckgang'] + 5
    return bool(ok and RES['kosten_0.35'][nm]['rendite'] > RES['kosten_0.35']['V3']['rendite'])
RES['bestanden'] = {nm: passed(nm) for nm in ('S1', 'S2')}
print('Bestanden:', RES['bestanden'], flush=True)
json.dump(RES, open(os.path.join(OUT, 'short.json'), 'w'), indent=1)
