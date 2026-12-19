#!/usr/bin/env python3
"""Papier-Test: Trendfolge mit mehreren Tagen Haltedauer (Krypto, Tageskerzen aus den 1h-Daten).

Strategien (Long, Spot, keine Hebel):
  BTC kaufen und halten (Vergleich)
  BTC mit Marktfilter: halten, solange BTC ueber dem 200-Tage-Durchschnitt (bzw. 50 Tage) schliesst
  BTC EMA 20/50 und Donchian 20/10
  Momentum-Rotation: jeden Montag die N staerksten Coins der letzten L Tage kaufen, mit/ohne Marktfilter
  Ausbruch mit nachgezogenem Stop (3 x ATR), hoechstens 20 Tage, max. 5 Positionen, Marktfilter
Kosten je Seite 0,5 % (Varianten 0,3 % und 0,9 %). Gehandelt wird zum Tagesschluss (Rotation, BTC) bzw. zur
naechsten Eroeffnung (Ausbruch). Coins, die eingestellt wurden, bleiben drin (letzter Kurs gilt als Verkauf).
Aufruf: python trend.py <binance_1h.npz> <ausgabeordner>
"""
import sys, os, json, time
import numpy as np, pandas as pd

SRC, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
COST = {'mittel': 0.005, 'niedrig': 0.003, 'hoch': 0.009}
START, SPLIT, LIQ = pd.Timestamp('2021-08-01'), pd.Timestamp('2024-01-01'), 5e6
t0 = time.time()
log = lambda *a: print(f'[{time.time() - t0:5.0f}s]', *a, flush=True)

# ---------- Tageskerzen bauen ----------
Z = np.load(SRC)
syms, off = [str(s) for s in Z['syms']], Z['off']
fr = {}
for i, s in enumerate(syms):
    a, b = off[i], off[i + 1]
    df = pd.DataFrame({'d': Z['t'][a:b].astype(np.int64) // 24, 'o': Z['o'][a:b], 'h': Z['h'][a:b], 'l': Z['l'][a:b],
                       'c': Z['c'][a:b], 'q': Z['qv'][a:b]})
    g = df.groupby('d').agg(o=('o', 'first'), h=('h', 'max'), l=('l', 'min'), c=('c', 'last'), q=('q', 'sum'),
                            n=('c', 'size'))
    fr[s] = g[g.n >= 20].astype(np.float64)
days = sorted(set().union(*[set(g.index) for g in fr.values()]))
IDX = pd.to_datetime(np.array(days) * 86400, unit='s')
M = {k: pd.DataFrame({s: g[k] for s, g in fr.items()}).reindex(days).set_axis(IDX) for k in ('o', 'h', 'l', 'c', 'q')}
O, H, L, C, Q = (M[k] for k in ('o', 'h', 'l', 'c', 'q'))
log('Tageskerzen:', C.shape, IDX[0].date(), '->', IDX[-1].date())

R = C.pct_change(fill_method=None).fillna(0.0)
liq = Q.rolling(30, min_periods=20).median().shift(1)
hist = C.notna().cumsum()
ELIG = (liq >= LIQ) & (hist >= 60) & C.notna()
btc = C['BTCUSDT']
UP200 = (btc > btc.rolling(200).mean()).fillna(False)
UP50 = (btc > btc.rolling(50).mean()).fillna(False)
DATES = IDX[IDX >= START]


def metrics(eq, trades):
    eq = eq[eq.index >= START]
    r = eq.pct_change().fillna(0.0)
    mon = eq.resample('ME').last().pct_change()
    mon.iloc[0] = eq.resample('ME').last().iloc[0] / eq.iloc[0] - 1
    yr = eq.resample('YE').last()
    yrs = {int(d.year): float((v / (yr.shift(1).get(d) if not np.isnan(yr.shift(1).get(d, np.nan)) else eq.iloc[0]) - 1) * 100)
           for d, v in yr.items()}
    seg = lambda a, b: float((eq[(eq.index >= a) & (eq.index < b)].iloc[-1] / eq[eq.index < a].iloc[-1] - 1) * 100) if (eq.index < a).any() else float((eq[eq.index < b].iloc[-1] / eq.iloc[0] - 1) * 100)
    tr = np.array([x[3] for x in trades]) if trades else np.empty(0)
    n_years = (eq.index[-1] - eq.index[0]).days / 365.25
    return dict(gesamt_prozent=float((eq.iloc[-1] / eq.iloc[0] - 1) * 100),
                je_jahr_prozent=float(((eq.iloc[-1] / eq.iloc[0]) ** (1 / n_years) - 1) * 100),
                max_rueckgang_prozent=float(((eq.cummax() - eq) / eq.cummax()).max() * 100),
                monate_im_plus_prozent=float((mon > 0).mean() * 100), monate=int(len(mon)),
                lern_prozent=seg(START, SPLIT), test_prozent=seg(SPLIT, pd.Timestamp('2100-01-01')),
                jahre=yrs, trades=int(len(tr)),
                trefferquote=float((tr > 0).mean() * 100) if len(tr) else None,
                netto_je_trade=float(tr.mean() * 100) if len(tr) else None,
                schwankung_jahr_prozent=float(r.std() * np.sqrt(365) * 100))


def run_weights(target, cs, every=None):
    """target(d) -> dict Symbol->Gewicht (oder None = nichts aendern). Handel zum Tagesschluss."""
    hold, cash, eq, trades, entry = {}, 1.0, [], [], {}
    for d in DATES:
        for s in list(hold):
            hold[s] *= 1 + R.at[d, s]
        tw = target(d)
        if tw is not None:
            tot = cash + sum(hold.values())
            new = {s: w * tot for s, w in tw.items() if w > 0}
            turn = sum(abs(new.get(s, 0.0) - hold.get(s, 0.0)) for s in set(new) | set(hold))
            cost = turn * cs
            if new:
                k = (tot - cost) / tot
                new = {s: v * k for s, v in new.items()}
            for s in set(hold) - set(new):                       # verkauft
                p0, p1 = entry.pop(s), C.at[d, s] if not np.isnan(C.at[d, s]) else C[s][:d].dropna().iloc[-1]
                trades.append((s, None, d, (p1 / p0) * (1 - cs) / (1 + cs) - 1))
            for s in set(new) - set(hold):                       # gekauft
                entry[s] = C.at[d, s]
            cash = tot - cost - sum(new.values())
            hold = new
        eq.append(cash + sum(hold.values()))
    return pd.Series(eq, index=DATES), trades


def state_series(enter, exit_):
    """Zustandsmaschine: drin ab enter=True, raus bei exit_=True."""
    st, out = False, []
    for e, x in zip(enter.to_numpy(), exit_.to_numpy()):
        if not st and e:
            st = True
        elif st and x:
            st = False
        out.append(st)
    return pd.Series(out, index=enter.index)


RES = {}


def keep(name, eq, trades, primary=False):
    m = metrics(eq, trades)
    m['haupt'] = primary
    RES[name] = m
    log(f"{name:58s} gesamt {m['gesamt_prozent']:8.1f}%  Lern {m['lern_prozent']:7.1f}%  Test {m['test_prozent']:7.1f}%  "
        f"MaxRueck {m['max_rueckgang_prozent']:5.1f}%  Monate+ {m['monate_im_plus_prozent']:4.0f}%  Trades {m['trades']}")


MON = set(DATES[DATES.weekday == 0])


def rotation(n, lb, filt):
    mom = C / C.shift(lb) - 1
    cur = {}

    def target(d):
        nonlocal cur
        if filt is not None and not filt[d]:
            cur = {}
            return {}
        if d not in MON and cur:
            return None
        if d not in MON and not cur:
            return None if filt is None else ({} if not cur else None)
        sc = mom.loc[d][ELIG.loc[d]].dropna()
        top = sc.sort_values(ascending=False).head(n)
        top = top[top > 0]                                       # nur Coins mit positivem Momentum
        cur = {s: 1.0 / n for s in top.index}
        return cur
    return target


def breakout(cs, filt=UP200, slots=5, k_atr=3.0, max_days=20):
    tr_ = pd.concat([H - L, (H - C.shift(1)).abs(), (L - C.shift(1)).abs()]).groupby(level=0).max()
    atr = tr_.rolling(14, min_periods=14).mean()
    sig = (C > C.shift(1).rolling(20).max()) & (Q > 1.5 * Q.shift(1).rolling(20).mean()) & ELIG
    mom = C / C.shift(28) - 1
    Oa, Ha, La, Ca = O.to_numpy(), H.to_numpy(), L.to_numpy(), C.to_numpy()
    A, S, MOMa = atr.to_numpy(), sig.to_numpy(), mom.to_numpy()
    di = {d: i for i, d in enumerate(IDX)}
    col = {s: j for j, s in enumerate(C.columns)}
    cash, pos, eq, trades, pending = 1.0, [], [], [], []
    last_eq = 1.0
    for d in DATES:
        i = di[d]
        for j in pending:                                          # Einstieg zur Eroeffnung
            if len(pos) >= slots or any(p['j'] == j for p in pos) or np.isnan(Oa[i, j]) or np.isnan(A[i - 1, j]):
                continue
            alloc = min(last_eq / slots, cash)
            if alloc <= 0:
                continue
            qty = alloc / (Oa[i, j] * (1 + cs))
            cash -= alloc
            pos.append(dict(j=j, qty=qty, alloc=alloc, stop=Oa[i, j] - k_atr * A[i - 1, j], hh=Oa[i, j], a=A[i - 1, j], n=0, d=d))
        pending = []
        keep_pos = []
        for p in pos:
            j = p['j']
            o_, h_, l_, c_ = Oa[i, j], Ha[i, j], La[i, j], Ca[i, j]
            px = None
            if np.isnan(c_):                                       # keine Daten (eingestellt): zum letzten Kurs raus
                last = C.iloc[:i + 1, j].dropna()
                px = last.iloc[-1] if len(last) else p['stop']
            elif l_ <= p['stop']:
                px = o_ if o_ < p['stop'] else p['stop']
            else:
                p['hh'] = max(p['hh'], h_)
                p['stop'] = max(p['stop'], p['hh'] - k_atr * p['a'])
                p['n'] += 1
                if p['n'] >= max_days or (filt is not None and not filt[d]):
                    px = c_
            if px is not None:
                proceeds = p['qty'] * px * (1 - cs)
                cash += proceeds
                trades.append((C.columns[j], p['d'], d, proceeds / p['alloc'] - 1))
            else:
                keep_pos.append(p)
        pos = keep_pos
        val = cash + sum(p['qty'] * (Ca[i, p['j']] if not np.isnan(Ca[i, p['j']]) else 0) for p in pos)
        eq.append(val)
        last_eq = val
        if filt is None or filt[d]:                                # Signale zum Schluss, Einstieg morgen
            js = np.flatnonzero(np.nan_to_num(S[i].astype(float)) > 0)
            js = sorted(js, key=lambda j: -np.nan_to_num(MOMa[i, j]))
            pending = list(js[:slots * 2])
    return pd.Series(eq, index=DATES), trades



cs0 = COST['mittel']
D = {}
b = C['BTCUSDT']
D['btc_nan_tage'] = [str(x.date()) for x in b[b.isna()].index][:40]
D['btc_nan_anzahl'] = int(b.isna().sum())
sma = b.rolling(200).mean()
D['btc_sma200_nan_ab_start'] = int(sma[sma.index >= START].isna().sum())
sw = UP200.astype(int).diff().fillna(0)
ev = sw[(sw != 0) & (sw.index >= START)]
D['btc_filter_wechsel'] = [f"{d.date()} {'KAUF' if v > 0 else 'VERKAUF'} Schluss {b[d]:.0f} SMA200 {sma[d]:.0f}" for d, v in ev.items()][:40]
eq, tr = run_weights(lambda d: {'BTCUSDT': 1.0} if UP200[d] else {}, cs0)
D['btc_filter_equity'] = {str(d.date()): round(float(v), 4) for d, v in eq.resample('QE').last().items()}
D['btc_filter_trades'] = [f"{s} {e} {x.date()} {r*100:+.1f}%" for s, e, x, r in tr][:40]
D['btc_schluss_monatlich_2021'] = {str(d.date()): round(float(v)) for d, v in b[(b.index >= '2021-07-01') & (b.index < '2022-01-31')].resample('ME').last().items()}
eq, tr = run_weights(rotation(5, 28, UP200), cs0)
t = sorted(tr, key=lambda x: x[3])
D['rotation_schlechteste'] = [f"{s} bis {x.date()} {r*100:+.1f}%" for s, e, x, r in t[:25]]
D['rotation_beste'] = [f"{s} bis {x.date()} {r*100:+.1f}%" for s, e, x, r in t[-10:]]
rr = np.array([x[3] for x in tr])
D['rotation_trades'] = dict(n=len(rr), unter_minus50=int((rr < -0.5).sum()), unter_minus80=int((rr < -0.8).sum()), median=float(np.median(rr) * 100), mittel=float(rr.mean() * 100))
# grosse Tagesspruenge (Datenbrueche?) bei liquiden Coins
J = R.where(ELIG)
big = J.stack()
big = big[(big < -0.7) | (big > 3.0)].sort_values()
D['tagesspruenge_liquide'] = [f"{d.date()} {s} {v*100:+.0f}%" for (d, s), v in big.head(25).items()] + [f"{d.date()} {s} {v*100:+.0f}%" for (d, s), v in big.tail(15).items()]
D['tagesspruenge_anzahl'] = int(len(big))
eqb, trb = breakout(cs0)
tb = sorted(trb, key=lambda x: x[3])
rb = np.array([x[3] for x in trb])
D['ausbruch_schlechteste'] = [f"{s} {e.date()} bis {x.date()} {r*100:+.1f}%" for s, e, x, r in tb[:15]]
D['ausbruch_trades'] = dict(n=len(rb), unter_minus50=int((rb < -0.5).sum()), median=float(np.median(rb) * 100), mittel=float(rb.mean() * 100), treffer=float((rb > 0).mean() * 100))
json.dump(D, open(os.path.join(OUT, 'diag.json'), 'w'), indent=1, default=str)
print(json.dumps(D, indent=1, default=str)[:20000])
