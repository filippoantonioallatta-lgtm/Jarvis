#!/usr/bin/env python3
"""Papier-Test 22.12.2026: Depot B (V3) auf ungesehenen Jahren, dazu Limit-Auftraege und Mischregel.
Nur Lesen und Rechnen, am Bot wird dadurch nichts geaendert.

Vorab festgelegt (vor dem Rechnen):
  Daten    : Spot-Tageskerzen BTCUSDT und ETHUSDT von data.binance.vision, 08/2017 bis 11/2026 (UTC-Tage).
  Fenster  : GESEHEN   01.08.2021-30.11.2026 (dort wurde V3 ausgewaehlt; die Zahlen vom 21.12. muessen sich wiederholen).
             UNGESEHEN 05.03.2018-31.07.2021 (200 Tage Anlauf ab Datenstart 17.08.2017; fuer Depot B nie benutzt).
             Teilzeitraeume ungesehen: 2018-03..2019-03, 2019-04..2020, 2021-01..2021-07; gesehen wie am 21.12.
  Kosten   : je Seite cs = 0,35 % (Bitvavo Market inkl. Schlupf) und 0,9 % (Kraken Stufe 1 Market).
             Entscheidung zum Tagesschluss (UTC), Ausfuehrung zum Schlusskurs, wie im Bot.
  HALTEN   : BTC am ersten Tag kaufen und halten.
  B0       : nur BTC, voll investiert, solange der Schlusskurs ueber dem 200-Tage-Schnitt liegt.
  V1       : je halb BTC und ETH, jede Haelfte voll investiert ueber dem 200-Tage-Schnitt.
  V2       : nur BTC, Anteil min(1, 50 % / Schwankung der letzten 30 Tage) ueber dem 200-Tage-Schnitt.
  V3       : Depot B seit v8: je halb BTC und ETH, Anteil wie V2, Umschichten ab 10 Prozentpunkten Abweichung.
  M        : wie V3, aber das Schnitt-Signal ist der Mittelwert aus drei Signalen (Schluss ueber dem 50-, 100- und
             200-Tage-Schnitt); Anteil = Mittelwert x Schwankungsregel.
  E        : wie V3, aber jede Umschichtung ist ein Limit-Auftrag zum Schlusskurs des Entscheidungstags, gueltig am Folgetag:
             gefuellt zum Limitpreis mit Maker-Gebuehr 0,15 % (kein Schlupf), wenn der Kurs den Limitpreis durchlaeuft
             (Kauf: Tagestief unter dem Limit, Verkauf: Tageshoch ueber dem Limit); sonst Market-Auftrag zum Schlusskurs des
             Folgetags zu den normalen Kosten cs. Nur bei cs = 0,35 % gerechnet (Info: auch mit Maker 0,25 %).
  Kriterien:
   A1  V3 bestaetigt (ungesehen): Rendite > 0 bei beiden Kostenstufen; bei 0,35 % Sharpe(V3) >= Sharpe(HALTEN) und
       groesster Rueckgang(V3) <= 0,6 x groesster Rueckgang(HALTEN).
   A2  ETH und Schwankungsregel bestaetigt (ungesehen, 0,35 %): Sharpe(V3) >= Sharpe(B0) und Rueckgang(V3) <= Rueckgang(B0).
   M   M ersetzt V3 nur, wenn in BEIDEN Fenstern und bei BEIDEN Kostenstufen: Sharpe(M) > Sharpe(V3), Rueckgang(M) <=
       Rueckgang(V3) + 2 Prozentpunkte und Trades(M) <= 1,6 x Trades(V3).
   E   E ersetzt V3 nur, wenn in BEIDEN Fenstern bei 0,35 %: Rendite(E) >= Rendite(V3) + 3 Prozentpunkte, Sharpe(E) >= Sharpe(V3)
       und Rueckgang(E) <= Rueckgang(V3) + 2 Prozentpunkte.
  Info (kein Kriterium): Teilzeitraeume, Fuellquote von E, Lauf 2018-2026 am Stueck, Gegenprobe gegen short.json.
Aufruf: python long_test.py <ausgabeordner>      (LONG_SYNTH=1: Zufallsdaten, nur zum Programmtest)
"""
import io, os, sys, json, time, zipfile
import numpy as np, pandas as pd

OUT = sys.argv[1]
os.makedirs(OUT, exist_ok=True)
SYNTH = os.environ.get('LONG_SYNTH') == '1'
BASE = 'https://data.binance.vision/data/'
MONTHS = [f'{y}-{m:02d}' for y in range(2017, 2027) for m in range(1, 13) if '2017-08' <= f'{y}-{m:02d}' <= '2026-11']
T = pd.Timestamp
SEEN = (T('2021-08-01'), T('2026-12-01'))
UNSEEN = (T('2018-03-05'), T('2021-08-01'))
WINS = {'gesehen': SEEN, 'ungesehen': UNSEEN, 'gesamt': (UNSEEN[0], SEEN[1])}
PARTS = {
    'gesehen': [('2021-08..2022', '2021-08-01', '2023-01-01'), ('2023..2024', '2023-01-01', '2025-01-01'), ('2025..2026-11', '2025-01-01', '2026-12-01')],
    'ungesehen': [('2018-03..2019-03', '2018-03-05', '2019-04-01'), ('2019-04..2020', '2019-04-01', '2021-01-01'), ('2021-01..2021-07', '2021-01-01', '2021-08-01')],
    'gesamt': [],
}
COSTS = (0.0035, 0.009)
MAKER, MAKER_ALT = 0.0015, 0.0025


def zcsv(url, S):
    for k in range(5):
        try:
            r = S.get(url, timeout=60)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            z = zipfile.ZipFile(io.BytesIO(r.content))
            return z.read(z.namelist()[0]).decode()
        except Exception as e:
            if k == 4:
                print('Fehler', url, e, flush=True)
                return None
            time.sleep(2 + 3 * k)


def klines(sym, S):
    rows = []
    for m in MONTHS:
        t = zcsv(f'{BASE}spot/monthly/klines/{sym}/1d/{sym}-1d-{m}.zip', S)
        if not t:
            continue
        for line in t.strip().splitlines():
            p = line.split(',')
            if not p[0].isdigit():
                continue
            ts = int(p[0])
            ts = ts // 1000 if ts > 10 ** 14 else ts            # ab 2025 Mikrosekunden
            rows.append((ts, float(p[2]), float(p[3]), float(p[4])))
    df = pd.DataFrame(rows, columns=['t', 'h', 'l', 'c']).drop_duplicates('t').sort_values('t')
    df.index = pd.to_datetime(df.t, unit='ms').dt.normalize()
    return df[['h', 'l', 'c']]


def synth(seed, corr_to=None):
    rng = np.random.default_rng(seed)
    idx = pd.date_range('2017-08-17', '2026-11-30', freq='D')
    r = rng.normal(0.0008, 0.03, len(idx))
    if corr_to is not None:
        r = 0.7 * corr_to + 0.3 * r
    c = 100 * np.exp(np.cumsum(r))
    h = c * (1 + np.abs(rng.normal(0, 0.012, len(idx))))
    l = c * (1 - np.abs(rng.normal(0, 0.012, len(idx))))
    return pd.DataFrame({'h': h, 'l': l, 'c': c}, index=idx), r


def prepare(k):
    full = pd.date_range(k.index[0], k.index[-1], freq='D')
    miss = len(full) - len(k)
    k = k.reindex(full)
    k['c'] = k['c'].ffill()
    k['h'] = k['h'].fillna(k['c'])
    k['l'] = k['l'].fillna(k['c'])
    return k, miss


def arrays(k):
    c = k.c.to_numpy(float)
    r = np.concatenate([[0.0], c[1:] / c[:-1] - 1])
    vol = (pd.Series(np.log(c)).diff().rolling(30).std() * np.sqrt(365)).to_numpy()
    s = pd.Series(c)
    sma = {n: s.rolling(n).mean().to_numpy() for n in (50, 100, 200)}
    s200 = (c > sma[200]).astype(float)
    sM = ((c > sma[50]).astype(float) + (c > sma[100]).astype(float) + (c > sma[200]).astype(float)) / 3.0
    return dict(idx=k.index, c=c, l=k.l.to_numpy(float), h=k.h.to_numpy(float), r=r, vol=vol, s200=s200, sM=sM)


D, GAPS = {}, {}
if SYNTH:
    kb, rb = synth(1)
    ke, _ = synth(2, rb)
    raw = {'BTC': kb, 'ETH': ke}
else:
    import requests
    S = requests.Session()
    raw = {c: klines(sym, S) for c, sym in (('BTC', 'BTCUSDT'), ('ETH', 'ETHUSDT'))}
for c, k in raw.items():
    k, miss = prepare(k)
    D[c] = arrays(k)
    GAPS[c] = int(miss)
    print(c, 'Tageskerzen', k.index[0].date(), '->', k.index[-1].date(), len(k), '| aufgefuellte Luecken:', miss, flush=True)


def sleeve(c, cs, win, mode='s200', tv=0.5, limit=False, cm=MAKER, band=0.10):
    d = D[c]
    cl, lo, hi, R = d['c'], d['l'], d['h'], d['r']
    i0, i1 = d['idx'].searchsorted(win[0]), d['idx'].searchsorted(win[1])
    with np.errstate(divide='ignore', invalid='ignore'):
        size = np.ones_like(cl) if tv is None else np.minimum(1.0, tv / d['vol'])
    tgt = np.nan_to_num(d[mode] * size, nan=0.0)
    E, Cc, pend = 0.0, 1.0, None
    eq, trades, filled, unfilled = [], 0, 0, 0
    for i in range(i0, i1):
        E *= 1 + R[i]
        tot = Cc + E
        if pend is not None:                                # nicht gefuellter Limit-Auftrag: Market zum heutigen Schlusskurs
            w = E / tot if tot > 0 else 0.0
            t, pend = pend, None
            fee = abs(t - w) * tot * cs
            tot -= fee
            E, Cc = t * tot, (1 - t) * tot
            trades += 1
        w = E / tot if tot > 0 else 0.0
        t = float(tgt[i])
        flip = (t == 0.0 and w != 0.0) or (t != 0.0 and w == 0.0) or (t != 0.0 and abs(t - w) > band)
        if flip:
            if not limit:
                fee = abs(t - w) * tot * cs
                tot -= fee
                E, Cc = t * tot, (1 - t) * tot
                trades += 1
            else:
                ok = False
                if i + 1 < len(cl):
                    ok = (lo[i + 1] < cl[i]) if t > w else (hi[i + 1] > cl[i])
                if ok:                                      # Kurs hat den Limitpreis am Folgetag durchlaufen
                    fee = abs(t - w) * tot * cm
                    tot -= fee
                    E, Cc = t * tot, (1 - t) * tot
                    trades += 1
                    filled += 1
                else:
                    pend = t
                    unfilled += 1
        eq.append(Cc + E)
    return pd.Series(eq, index=d['idx'][i0:i1]), trades, filled, unfilled


STRATS = {
    'B0': dict(coins=('BTC',), mode='s200', tv=None),
    'V1': dict(coins=('BTC', 'ETH'), mode='s200', tv=None),
    'V2': dict(coins=('BTC',), mode='s200', tv=0.5),
    'V3': dict(coins=('BTC', 'ETH'), mode='s200', tv=0.5),
    'M': dict(coins=('BTC', 'ETH'), mode='sM', tv=0.5),
}


def run(nm, cs, win, limit=False, cm=MAKER):
    sp = STRATS[nm]
    eqs, tr, fl, un = [], 0, 0, 0
    for c in sp['coins']:
        e, t_, f_, u_ = sleeve(c, cs, win, sp['mode'], sp['tv'], limit, cm)
        eqs.append(e)
        tr += t_
        fl += f_
        un += u_
    return sum(eqs) / len(eqs), tr, fl, un


def hold(cs, win):
    d = D['BTC']
    i0, i1 = d['idx'].searchsorted(win[0]), d['idx'].searchsorted(win[1])
    return pd.Series((1 - cs) * d['c'][i0:i1] / d['c'][i0], index=d['idx'][i0:i1])


def stats(eq):
    r = eq.pct_change().fillna(eq.iloc[0] - 1)
    yrs = (eq.index[-1] - eq.index[0]).days / 365.25
    return dict(rendite=float((eq.iloc[-1] - 1) * 100), jahr=float((max(eq.iloc[-1], 1e-9) ** (1 / yrs) - 1) * 100),
                sharpe=float(r.mean() / r.std() * np.sqrt(365)) if r.std() > 0 else 0.0,
                max_rueckgang=float((1 - eq / eq.cummax()).max() * 100))


def part_stats(eq, parts):
    out = {}
    for lab, a, b in parts:
        e = eq[(eq.index >= a) & (eq.index < b)]
        prev = eq[eq.index < a]
        base = prev.iloc[-1] if len(prev) else 1.0
        r = pd.concat([pd.Series([base]), e.reset_index(drop=True)]).pct_change().dropna()
        out[lab] = dict(rendite=float((e.iloc[-1] / base - 1) * 100),
                        sharpe=float(r.mean() / r.std() * np.sqrt(365)) if r.std() > 0 else 0.0,
                        max_rueckgang=float((1 - e / e.cummax()).max() * 100))
    return out


RES = {'luecken': GAPS, 'fenster': {}}
for wn, win in WINS.items():
    RES['fenster'][wn] = {}
    for cs in COSTS:
        key = f'kosten_{cs * 100:.2f}'
        R = {'HALTEN': dict(stats(hold(cs, win)), teil=part_stats(hold(cs, win), PARTS[wn]))}
        for nm in STRATS:
            eq, tr, _, _ = run(nm, cs, win)
            R[nm] = dict(stats(eq), trades=tr, teil=part_stats(eq, PARTS[wn]))
        if cs == COSTS[0]:
            for lab, cm in (('E', MAKER), ('E_maker0.25', MAKER_ALT)):
                eq, tr, fl, un = run('V3', cs, win, limit=True, cm=cm)
                R[lab] = dict(stats(eq), trades=tr, gefuellt=fl, nicht_gefuellt=un,
                              fuellquote=float(fl / max(fl + un, 1)), teil=part_stats(eq, PARTS[wn]))
        RES['fenster'][wn][key] = R
        for nm, v in R.items():
            print(f"{wn:9s} {key} {nm:11s} Rendite {v['rendite']:8.1f} %  p.a. {v['jahr']:6.1f} %  Sharpe {v['sharpe']:5.2f}  "
                  f"MaxRueck {v['max_rueckgang']:5.1f} %  Trades {v.get('trades', 1):4d}"
                  + (f"  gefuellt {v['fuellquote'] * 100:4.0f} %" if 'fuellquote' in v else '')
                  + ' | ' + ' | '.join(f"{p}: {t['rendite']:7.1f} % S {t['sharpe']:5.2f} DD {t['max_rueckgang']:4.1f}" for p, t in v['teil'].items()), flush=True)

# Gegenprobe: V3 im gesehenen Fenster muss die Zahlen vom 21.12. (short.json) wiederholen
REF = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ergebnisse', 'trend', 'short.json')
try:
    ref = json.load(open(REF))['kosten_0.35']['V3']
    me = RES['fenster']['gesehen']['kosten_0.35']['V3']
    RES['gegenprobe_v3'] = dict(referenz=dict(rendite=ref['rendite'], sharpe=ref['sharpe'], max_rueckgang=ref['max_rueckgang'], trades=ref['trades']),
                                hier=dict(rendite=me['rendite'], sharpe=me['sharpe'], max_rueckgang=me['max_rueckgang'], trades=me['trades']),
                                identisch=bool(abs(ref['rendite'] - me['rendite']) < 0.05 and ref['trades'] == me['trades']))
    print('Gegenprobe V3 (gesehen, 0,35 %):', RES['gegenprobe_v3'], flush=True)
except Exception as e:
    RES['gegenprobe_v3'] = dict(fehler=str(e)[:200])
    print('Gegenprobe nicht moeglich:', e, flush=True)


def g(w, key, nm, f):
    return RES['fenster'][w][key][nm][f]


K1, K2 = 'kosten_0.35', 'kosten_0.90'
A1 = bool(g('ungesehen', K1, 'V3', 'rendite') > 0 and g('ungesehen', K2, 'V3', 'rendite') > 0
          and g('ungesehen', K1, 'V3', 'sharpe') >= g('ungesehen', K1, 'HALTEN', 'sharpe')
          and g('ungesehen', K1, 'V3', 'max_rueckgang') <= 0.6 * g('ungesehen', K1, 'HALTEN', 'max_rueckgang'))
A2 = bool(g('ungesehen', K1, 'V3', 'sharpe') >= g('ungesehen', K1, 'B0', 'sharpe')
          and g('ungesehen', K1, 'V3', 'max_rueckgang') <= g('ungesehen', K1, 'B0', 'max_rueckgang'))
M_OK = bool(all(g(w, k, 'M', 'sharpe') > g(w, k, 'V3', 'sharpe')
                and g(w, k, 'M', 'max_rueckgang') <= g(w, k, 'V3', 'max_rueckgang') + 2
                and g(w, k, 'M', 'trades') <= 1.6 * g(w, k, 'V3', 'trades')
                for w in ('gesehen', 'ungesehen') for k in (K1, K2)))
E_OK = bool(all(g(w, K1, 'E', 'rendite') >= g(w, K1, 'V3', 'rendite') + 3
                and g(w, K1, 'E', 'sharpe') >= g(w, K1, 'V3', 'sharpe')
                and g(w, K1, 'E', 'max_rueckgang') <= g(w, K1, 'V3', 'max_rueckgang') + 2
                for w in ('gesehen', 'ungesehen')))
RES['bestanden'] = {'A1_V3_bestaetigt': A1, 'A2_ETH_und_Schwankung_bestaetigt': A2, 'M_ersetzt_V3': M_OK, 'E_ersetzt_V3': E_OK}
print('Bestanden:', RES['bestanden'], flush=True)
json.dump(RES, open(os.path.join(OUT, 'long.json'), 'w'), indent=1)
