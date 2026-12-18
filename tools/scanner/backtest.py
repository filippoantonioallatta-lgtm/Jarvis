#!/usr/bin/env python3
"""Papier-Test des Trend-Scanners auf 1h-Kerzen (Krypto).

Frage: Findet ein Scanner ueber viele Coins Stellen, an denen ein Aufwaertstrend gerade entsteht
und die nach Kosten Gewinn bringen, wenn eine Position hoechstens 24 Stunden gehalten wird?

Ablauf
1. Fuer jedes Signal (Ausbrueche, 61 TA-Lib-Kerzenmuster in drei Varianten, Doppelboden,
   umgekehrte Schulter-Kopf-Schulter, Vergleichssignale) werden alle Trades simuliert:
   Kauf zur Eroeffnung der naechsten Stunde, Stop 2 x ATR, nachgezogener Stop, spaetestens nach 24 h raus.
2. Lernzeitraum 2021-2023: Signale mit klar positivem Ergebnis nach Kosten werden ausgewaehlt.
3. Testzeitraum 2024-2026 (vorher nicht angesehen): ausgewaehlte Signale als Scanner mit
   hoechstens 4 gleichzeitigen Positionen zu je 100 EUR, verglichen mit zufaelligen Einstiegen.
Aufruf: python backtest.py <binance_1h.npz> <ausgabeordner>
"""
import sys, os, json, time
import numpy as np, pandas as pd, talib

SRC, OUT = sys.argv[1], sys.argv[2]
MODE = sys.argv[3] if len(sys.argv) > 3 else 'krypto'          # 'krypto' (1h-Kerzen) oder 'aktien' (Tageskerzen)
os.makedirs(OUT, exist_ok=True)
ATR_K, SLOTS, STAKE = 2.0, 4, 100.0
if MODE == 'krypto':
    UNIT, HOLD, HOLDS, BBWIN = 24, 24, (4, 12, 24), 240        # Zeiteinheit Stunde, 24 Kerzen = 1 Tag
    LIQ = float(os.environ.get('LIQ', 5e6))                    # Mindest-Tagesumsatz in USDT (Median 30 Tage)
    COST = {'mittel': 0.005, 'niedrig': 0.003, 'hoch': 0.009}  # je Seite: Gebuehr + Slippage (Kraken Stufe 1 ca.)
    TRAIN_END = '2024-01-01'
else:
    UNIT, HOLD, HOLDS, BBWIN = 1, 1, (1,), 120                 # Zeiteinheit Tag: Kauf zur Eroeffnung, Verkauf spaetestens zum Schluss
    LIQ = float(os.environ.get('LIQ', 2e7))                    # Mindest-Tagesumsatz 20 Mio. (USD/EUR)
    COST = {'mittel': 0.001, 'niedrig': 0.0005, 'hoch': 0.0025}
    TRAIN_END = '2021-01-01'
SEC = 86400 // UNIT                                              # Sekunden je Zeiteinheit (Stunde bzw. Tag)
TRAIN_END_H = int(pd.Timestamp(TRAIN_END).value // 1_000_000_000 // SEC)
PATS = talib.get_function_groups()['Pattern Recognition']
t0 = time.time()
log = lambda *a: print(f'[{time.time() - t0:6.0f}s]', *a, flush=True)

Z = np.load(SRC)
SYMS, OFF = [str(s) for s in Z['syms']], Z['off']
if MODE == 'krypto':
    ZT, ZO, ZH, ZL, ZC, ZQ = (Z[k] for k in ('t', 'o', 'h', 'l', 'c', 'qv'))
else:
    ZT, ZO, ZH, ZL, ZC = (Z[k] for k in ('d', 'o', 'h', 'l', 'c'))
    ZQ = (Z['c'].astype(np.float64) * Z['v']).astype(np.float32)   # Tagesumsatz in Waehrung
DAY0 = int(ZT.min()) // UNIT
NDAY = int(ZT.max()) // UNIT - DAY0 + 1
log(len(SYMS), 'Symbole,', len(ZT), 'Stundenkerzen, Tage', NDAY)


def series(i):
    a, b = OFF[i], OFF[i + 1]
    return (ZT[a:b].astype(np.int64), ZO[a:b].astype(np.float64), ZH[a:b].astype(np.float64),
            ZL[a:b].astype(np.float64), ZC[a:b].astype(np.float64), ZQ[a:b].astype(np.float64))


if MODE == 'krypto':   # Marktfilter: Bitcoin ueber seinem 20-Tage-Durchschnitt (480 Stunden)
    bi = SYMS.index('BTCUSDT')
    BT, _, _, _, BC, _ = series(bi)
    BUP = BC > talib.EMA(BC, 480)
else:                  # Marktfilter: gleichgewichteter Index aller Werte ueber seinem 50-Tage-Durchschnitt
    rets = {}
    for i in range(len(SYMS)):
        tt, _, _, _, cc, _ = series(i)
        r = pd.Series(cc[1:] / cc[:-1] - 1, index=tt[1:])
        rets[i] = r[(r.abs() < 0.5)]
    med = pd.concat(rets, axis=1).median(axis=1).sort_index()
    BT = med.index.to_numpy(np.int64)
    BC = (1 + med.fillna(0)).cumprod().to_numpy()
    BUP = BC > talib.EMA(BC, 50)


def btc_up(t):
    p = np.searchsorted(BT, t, 'right') - 1
    return np.where(p >= 0, BUP[np.clip(p, 0, None)], False)


def shift(x, k=1, fill=np.nan):
    y = np.empty_like(x, dtype=np.float64)
    y[:k] = fill
    y[k:] = x[:-k]
    return y


def rolling(x, n, fn):
    return getattr(pd.Series(x).rolling(n, min_periods=n), fn)().to_numpy()


def pivots(x, w, kind):
    r = pd.Series(x).rolling(2 * w + 1, center=True, min_periods=2 * w + 1)
    m = (r.min() if kind == 'low' else r.max()).to_numpy()
    return np.flatnonzero(x == m)


def formations(t, h, l, c, atr):
    """Doppelboden und umgekehrte Schulter-Kopf-Schulter nach Lehrbuch-Regeln (Pivot-Tiefs, Nackenlinie,
    Ausbruch per Schlusskurs). Signal erst, wenn das letzte Tief bestaetigt ist (5 Kerzen danach)."""
    W = 5
    lows = pivots(l, W, 'low')
    dbl, ihs = [], []
    n = len(c)

    def breakout(k_last, neck):
        a, b = k_last + W + 1, min(k_last + W + 49, n)
        if a >= b:
            return None
        seg = c[a:b]
        prev = c[a - 1:b - 1]
        j = np.flatnonzero((seg > neck) & (prev <= neck))
        if not len(j):
            return None
        # keine fruehere Ueberschreitung zwischen Bestaetigung und Ausbruch
        return a + j[0]

    for q in range(1, len(lows)):
        k2 = lows[q]
        for p in range(q - 1, max(-1, q - 4), -1):          # Doppelboden: eines der 3 vorigen Tiefs
            k1 = lows[p]
            if not (10 <= k2 - k1 <= 120):
                continue
            L1, L2 = l[k1], l[k2]
            if abs(L2 - L1) / L1 > 0.015:
                continue
            neck = h[k1:k2 + 1].max()
            if neck < max(L1, L2) * 1.03:
                continue
            if c[max(0, k1 - 48):k1 + 1].max() < L1 * 1.05:  # vorher ein Rueckgang
                continue
            i = breakout(k2, neck)
            if i is not None:
                dbl.append(i)
            break
        if q >= 2:                                           # Schulter-Kopf-Schulter (umgekehrt)
            ka, kb, kc = lows[q - 2], lows[q - 1], k2
            A, B, C = l[ka], l[kb], l[kc]
            if (5 <= kb - ka <= 72 and 5 <= kc - kb <= 72 and B <= min(A, C) * 0.99
                    and abs(A - C) / max(A, C) <= 0.03 and c[max(0, ka - 48):ka + 1].max() >= A * 1.03):
                neck = h[ka:kc + 1].max()
                i = breakout(kc, neck)
                if i is not None:
                    ihs.append(i)
    return np.unique(np.array(dbl, np.int64)), np.unique(np.array(ihs, np.int64))


def signals(si, only=None):
    """Alle Signale eines Symbols: Name -> (Signalkerze, Einstiegskerze). `only`: nur diese Namen."""
    t, o, h, l, c, q = series(si)
    n = len(c)
    atr = talib.ATR(h, l, c, 14)
    rsi = talib.RSI(c, 14)
    e20, e50, e200 = talib.EMA(c, 20), talib.EMA(c, 50), talib.EMA(c, 200)
    up, mid, lo = talib.BBANDS(c, 20, 2, 2)
    bbw = (up - lo) / mid
    bbr = pd.Series(bbw).rolling(BBWIN, min_periods=BBWIN // 2).rank(pct=True).to_numpy()
    hh20, hh48 = shift(rolling(h, 20, 'max')), shift(rolling(h, 48, 'max'))
    q20, q48 = shift(rolling(q, 20, 'mean')), shift(rolling(q, 48, 'mean'))
    rng = np.where(h > l, (c - l) / np.where(h > l, h - l, 1), 0.5)
    day = t // UNIT
    ud, inv = np.unique(day, return_inverse=True)
    dq = np.bincount(inv, weights=q)
    liq = pd.Series(dq).rolling(30, min_periods=10).median().shift(1).to_numpy()[inv]
    ok = (liq >= LIQ) & np.isfinite(atr) & (atr > 0) & np.isfinite(e200)
    mkt = btc_up(t)
    S = {}

    def add(name, mask, delay=1):
        if only is not None and name not in only:
            return
        i = np.flatnonzero(mask & ok)
        e = i + delay
        keep = e < n
        S[name] = (i[keep], e[keep])

    with np.errstate(invalid='ignore'):
        sqz = (shift(bbr) <= 0.2) & (c > hh20) & (q > 2 * q20) & (c > o)
        vbo = (c > hh48) & (q > 3 * q48) & (rng >= 0.75)
        down = (shift(c) < shift(e20)) & (shift(rsi) < 40)
        add('Ausbruch nach Ruhephase + Volumen', sqz)
        add('Ausbruch nach Ruhephase + Volumen, Markt steigt', sqz & mkt)
        add('Volumen-Ausbruch 48h', vbo)
        add('Volumen-Ausbruch 48h, Markt steigt', vbo & mkt)
        add('Vergleich: Ausbruch 20h ohne Filter', c > hh20)
        add('Vergleich: Trend laeuft schon (EMA 20>50>200)', (e20 > e50) & (e50 > e200) & (c > e20))
        add('Vergleich: Zufall (1 % der Kerzen)', np.random.default_rng(1000 + si).random(n) < 0.01)
        need = only is None or any(x.startswith('Formation') for x in only)
        dbl, ihs = formations(t, h, l, c, atr) if need else (np.empty(0, np.int64),) * 2
        m_dbl = np.zeros(n, bool); m_dbl[dbl] = True
        m_ihs = np.zeros(n, bool); m_ihs[ihs] = True
        add('Formation: Doppelboden', m_dbl)
        add('Formation: Doppelboden, Markt steigt', m_dbl & mkt)
        add('Formation: umgekehrte Schulter-Kopf-Schulter', m_ihs)
        add('Formation: umgekehrte SKS, Markt steigt', m_ihs & mkt)
        for p in PATS:
            nm = p[3:].lower()
            if only is not None and not any(x.startswith('Kerze ' + nm) and x[6 + len(nm):] in ('', ' nach Abverkauf', ' nach Abverkauf, bestaetigt') for x in only):
                continue
            v = getattr(talib, p)(o, h, l, c)
            bull = v > 0
            add('Kerze ' + nm, bull)
            add('Kerze ' + nm + ' nach Abverkauf', bull & down)
            conf = np.zeros(n, bool)
            conf[1:] = (bull & down)[:-1] & (c[1:] > h[:-1])      # naechste Kerze schliesst ueber dem Hoch
            add('Kerze ' + nm + ' nach Abverkauf, bestaetigt', conf)
    return (t, o, h, l, c, atr), S


def simulate(t, o, h, l, c, atr, sig, ent, hold=HOLD, trail=True):
    """Kauf zur Eroeffnung von ent; Stop ATR_K x ATR(Signal), nachgezogen; spaetestens nach `hold` Kerzen raus."""
    n = len(c)
    k = ent + hold - 1 < n
    sig, ent = sig[k], ent[k]
    k = (t[np.minimum(ent + hold - 1, n - 1)] - t[ent]) <= hold + 6   # keine grossen Datenluecken
    sig, ent = sig[k], ent[k]
    if not len(ent):
        return sig, ent, np.empty(0), np.empty(0), np.empty(0, np.int64)
    idx = ent[:, None] + np.arange(hold)[None, :]
    Ow, Hw, Lw, Cw = o[idx], h[idx], l[idx], c[idx]
    P = Ow[:, 0]
    sd = ATR_K * atr[sig]
    if trail:
        HH = np.maximum.accumulate(np.concatenate([P[:, None], Hw[:, :-1]], 1), axis=1)
        stop = np.maximum(HH - sd[:, None], (P - sd)[:, None])
    else:
        stop = np.repeat((P - sd)[:, None], hold, 1)
    hit = Lw <= stop
    anyh = hit.any(1)
    kk = np.where(anyh, hit.argmax(1), hold - 1)
    r = np.arange(len(ent))
    sk, ok_ = stop[r, kk], Ow[r, kk]
    X = np.where(anyh, np.where(ok_ < sk, ok_, sk), Cw[r, hold - 1])
    return sig, ent, P, X, kk + 1


def net(P, X, cs):
    return X * (1 - cs) / (P * (1 + cs)) - 1


# ---------------- Durchlauf 1: Scorecard fuer alle Signale ----------------
NAMES, ACC = [], {}


def acc(name):
    if name not in ACC:
        NAMES.append(name)
        ACC[name] = {k: np.zeros(NDAY) for k in ('n', 'w', 'g', 'm', 'lo', 'hi', 'p24')}
    return ACC[name]


for si, sym in enumerate(SYMS):
    (t, o, h, l, c, atr), S = signals(si)
    for name, (sig, ent) in S.items():
        A = acc(name)
        if not len(ent):
            continue
        sig2, ent2, P, X, held = simulate(t, o, h, l, c, atr, sig, ent)
        if not len(ent2):
            continue
        d = t[ent2] // UNIT - DAY0
        rm = net(P, X, COST['mittel'])
        for key, val in (('n', np.ones_like(rm)), ('w', (rm > 0).astype(float)), ('g', X / P - 1), ('m', rm),
                         ('lo', net(P, X, COST['niedrig'])), ('hi', net(P, X, COST['hoch'])),
                         ('p24', net(P, c[ent2 + HOLD - 1], COST['mittel']))):
            A[key] += np.bincount(d, weights=val, minlength=NDAY)
    if si % 25 == 0:
        log(f'{si + 1}/{len(SYMS)} {sym}')

TRAIN_D = TRAIN_END_H // UNIT - DAY0


def stat(A, a, b, boot=True):
    n = A['n'][a:b].sum()
    if n == 0:
        return dict(n=0)
    s = {k: A[k][a:b].sum() / n * 100 for k in ('g', 'm', 'lo', 'hi', 'p24')}
    s.update(n=int(n), win=A['w'][a:b].sum() / n * 100)
    if boot:
        days = np.flatnonzero(A['n'][a:b] > 0) + a          # Tages-Cluster-Bootstrap (Trades am selben Tag haengen zusammen)
        if len(days) >= 20:
            R = np.random.default_rng(11).integers(0, len(days), (1000, len(days)))
            mm, nn = A['m'][days][R].sum(1), A['n'][days][R].sum(1)
            v = mm / nn * 100
            s['ci'] = (float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5)))
    return s


rows = []
for name in NAMES:
    A = ACC[name]
    tr, te = stat(A, 0, TRAIN_D), stat(A, TRAIN_D, NDAY)
    grp = ('Kerzenmuster' if name.startswith('Kerze') else 'Formation' if name.startswith('Formation')
           else 'Vergleich' if name.startswith('Vergleich') else 'Ausbruch')
    rows.append(dict(signal=name, gruppe=grp,
                     lern_n=tr.get('n', 0), lern_treffer=tr.get('win'), lern_netto=tr.get('m'),
                     lern_brutto=tr.get('g'), lern_ci_lo=(tr.get('ci') or (None, None))[0],
                     test_n=te.get('n', 0), test_treffer=te.get('win'), test_netto=te.get('m'),
                     test_brutto=te.get('g'), test_ci_lo=(te.get('ci') or (None, None))[0],
                     test_ci_hi=(te.get('ci') or (None, None))[1], test_netto_niedrig=te.get('lo'),
                     test_netto_hoch=te.get('hi'), test_netto_24h_ohne_stop=te.get('p24')))
SC = pd.DataFrame(rows)
SC.to_csv(os.path.join(OUT, 'scorecard.csv'), index=False, float_format='%.4f')
log('Scorecard fertig:', len(SC), 'Signale')

# ---------------- Auswahl nur mit Lerndaten ----------------
sel = SC[(SC.lern_n >= 300) & (SC.lern_netto >= 0.25) & (SC.lern_ci_lo > 0) & (SC.gruppe != 'Vergleich')]
sel = sel.sort_values('lern_netto', ascending=False)
top10 = SC[(SC.lern_n >= 300) & (SC.gruppe != 'Vergleich')].sort_values('lern_netto', ascending=False).head(10)
log('Ausgewaehlt nach Lernzeitraum:', len(sel))

# ---------------- Durchlauf 2: Scanner-Simulation im Testzeitraum ----------------
RANK = {r.signal: r.lern_netto for r in sel.itertuples()}
want = set(RANK) | {'Vergleich: Zufall (1 % der Kerzen)'}
TR = []
for si, sym in enumerate(SYMS):
    (t, o, h, l, c, atr), S = signals(si, only=want)
    for name, (sig, ent) in S.items():
        if not len(ent):
            continue
        for hold in HOLDS:
            sig2, ent2, P, X, held = simulate(t, o, h, l, c, atr, sig, ent, hold=hold)
            m = t[ent2] >= TRAIN_END_H
            if m.any():
                TR.append(pd.DataFrame(dict(sym=sym, sig=name, hold=hold, ein=t[ent2][m], aus=t[ent2][m] + held[m],
                                            P=P[m], X=X[m])))
TR = pd.concat(TR, ignore_index=True) if TR else pd.DataFrame(columns=['sym', 'sig', 'hold', 'ein', 'aus', 'P', 'X'])
log('Kandidaten-Trades im Testzeitraum:', len(TR))


def portfolio(df, order, cs, hold):
    df = df[df.hold == hold].copy()
    if not len(df):
        return None
    df['rank'] = order(df)
    df = df.sort_values(['ein', 'rank'], ascending=[True, False])
    busy, open_, out = {}, [], []
    for r in df.itertuples():
        open_ = [x for x in open_ if x > r.ein]
        if len(open_) >= SLOTS or busy.get(r.sym, -1) > r.ein:
            continue
        open_.append(r.aus)
        busy[r.sym] = r.aus
        out.append((r.ein, r.aus, r.sym, r.sig, net(r.P, r.X, cs)))
    p = pd.DataFrame(out, columns=['ein', 'aus', 'sym', 'sig', 'netto'])
    p['eur'] = p.netto * STAKE
    days = (p.aus // UNIT).to_numpy()
    allday = np.arange(TRAIN_END_H // UNIT, int(ZT.max()) // UNIT + 1)
    pnl = pd.Series(p.eur.to_numpy()).groupby(days).sum().reindex(allday, fill_value=0.0)
    cum = pnl.cumsum()
    return dict(trades=len(p), treffer=float((p.netto > 0).mean() * 100), netto_je_trade=float(p.netto.mean() * 100),
                summe_eur=float(p.eur.sum()), eur_je_tag=float(pnl.mean()), tage_im_plus=float((pnl > 0).mean() * 100),
                tage_mit_trades=float((pnl != 0).mean() * 100), max_rueckgang_eur=float((cum.cummax() - cum).max()),
                bester_tag=float(pnl.max()), schlechtester_tag=float(pnl.min()), tage=len(allday),
                je_jahr={int(y): float(v) for y, v in p.groupby(pd.to_datetime(p.ein * SEC, unit='s').dt.year).eur.sum().items()})


res = {}
scan = TR[TR.sig.isin(RANK)]
rand = TR[TR.sig == 'Vergleich: Zufall (1 % der Kerzen)']
for hold in HOLDS:
    for cname, cs in COST.items():
        res[f'scanner_h{hold}_{cname}'] = portfolio(scan, lambda d: d.sig.map(RANK), cs, hold)
        res[f'zufall_h{hold}_{cname}'] = portfolio(rand, lambda d: np.random.default_rng(5).random(len(d)), cs, hold)

# Kaufen und Halten (Bitcoin) im Testzeitraum
k0 = np.searchsorted(BT, TRAIN_END_H)
res['markt_halten_prozent'] = float((BC[-1] / BC[k0] - 1) * 100) if k0 < len(BC) else None
res['auswahl'] = sel[['signal', 'lern_n', 'lern_netto', 'lern_ci_lo', 'test_n', 'test_netto', 'test_ci_lo',
                      'test_ci_hi', 'test_treffer']].to_dict('records')
res['top10_nach_lernzeitraum'] = top10[['signal', 'lern_n', 'lern_netto', 'test_n', 'test_netto',
                                         'test_treffer']].to_dict('records')
res['meta'] = dict(symbole=len(SYMS), halte_max_h=HOLD, atr_k=ATR_K, liquiditaet_usdt_tag=LIQ, plaetze=SLOTS,
                   einsatz_eur=STAKE, kosten_je_seite=COST, modus=MODE, test_ab=TRAIN_END, sekunden=round(time.time() - t0))
json.dump(res, open(os.path.join(OUT, 'ergebnis.json'), 'w'), indent=1, default=float)
log('fertig')
