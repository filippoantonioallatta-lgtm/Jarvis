#!/usr/bin/env python3
"""Papier-Test: Zusammenhaenge und wichtige Termine (Krypto, 2021 bis 11/2026).

A) Laufen Altcoins Bitcoin hinterher? (Stundenkerzen, Korb aller liquiden Altcoins)
B) Folgt Bitcoin den US-Aktien des Vortags? (gleichgewichteter Markt aus den S&P-500-Werten)
C) Wie reagiert Bitcoin auf Zinsentscheidungen der US-Notenbank (FOMC, 14:00 New York)?
   Schneiden Bot-artige Trades rund um die Termine schlechter ab (lohnt eine Pause)?
D) Was passiert nach ploetzlichen Kursspruengen (Stunde > 3 Standardabweichungen)?
Kosten je Seite 0,5 % wie im Worker. Aufruf: python zusammenhang.py <binance_1h.npz> <stocks_1d.npz> <ordner>
"""
import sys, os, json, time
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd

CR, ST, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(OUT, exist_ok=True)
CS, LIQ = 0.005, 5e6
NY = ZoneInfo('America/New_York')
t0 = time.time()
log = lambda *a: print(f'[{time.time() - t0:5.0f}s]', *a, flush=True)
FOMC = ['2021-01-27', '2021-03-17', '2021-04-28', '2021-06-16', '2021-07-28', '2021-09-22', '2021-11-03', '2021-12-15',
        '2022-01-26', '2022-03-16', '2022-05-04', '2022-06-15', '2022-07-27', '2022-09-21', '2022-11-02', '2022-12-14',
        '2023-02-01', '2023-03-22', '2023-05-03', '2023-06-14', '2023-07-26', '2023-09-20', '2023-11-01', '2023-12-13',
        '2024-01-31', '2024-03-20', '2024-05-01', '2024-06-12', '2024-07-31', '2024-09-18', '2024-11-07', '2024-12-18',
        '2025-01-29', '2025-03-19', '2025-05-07', '2025-06-18', '2025-07-30', '2025-09-17', '2025-10-29', '2025-12-10',
        '2026-01-28', '2026-03-18', '2026-04-29', '2026-06-17', '2026-07-29', '2026-09-16', '2026-10-28']
net = lambda g: (1 + g) * (1 - CS) / (1 + CS) - 1
RES = {}


def boot(x, groups, n=2000):
    """Mittelwert mit 95-%-Intervall; Bootstrap ueber Tage (Ereignisse am selben Tag haengen zusammen)."""
    x, groups = np.asarray(x, float), np.asarray(groups)
    ok = np.isfinite(x)
    x, groups = x[ok], groups[ok]
    if len(x) < 10:
        return dict(n=int(len(x)), mittel=float(x.mean() * 100) if len(x) else None)
    ug, inv = np.unique(groups, return_inverse=True)
    s, c = np.bincount(inv, weights=x), np.bincount(inv)
    R = np.random.default_rng(1).integers(0, len(ug), (n, len(ug)))
    m = s[R].sum(1) / c[R].sum(1)
    return dict(n=int(len(x)), mittel=float(x.mean() * 100), ci=[float(np.percentile(m, 2.5) * 100), float(np.percentile(m, 97.5) * 100)],
                im_plus=float((x > 0).mean() * 100))


# ---------- Krypto-Stundenmatrix ----------
Z = np.load(CR)
SY, OFF = [str(s) for s in Z['syms']], Z['off']
ZT = Z['t'].astype(np.int64)
T0, T1 = int(ZT.min()), int(ZT.max())
NH = T1 - T0 + 1
C = np.full((NH, len(SY)), np.nan, np.float32)
LQ = np.zeros((NH, len(SY)), bool)
for i in range(len(SY)):
    a, b = OFF[i], OFF[i + 1]
    t = ZT[a:b]
    C[t - T0, i] = Z['c'][a:b]
    ud, inv = np.unique(t // 24, return_inverse=True)
    dq = np.bincount(inv, weights=Z['qv'][a:b].astype(np.float64))
    med = pd.Series(dq).rolling(30, min_periods=10).median().shift(1).to_numpy()
    okd = ud[med >= LIQ]
    hrs = (np.repeat(okd * 24, 24) + np.tile(np.arange(24), len(okd))) - T0
    hrs = hrs[(hrs >= 0) & (hrs < NH)]
    LQ[hrs, i] = True
LQ &= np.isfinite(C)
BI = SY.index('BTCUSDT')
CB = C[:, BI].astype(np.float64)
RB = np.r_[np.nan, CB[1:] / CB[:-1] - 1]
DAY = (np.arange(NH) + T0) // 24
log('Stundenmatrix', C.shape, 'liquide Altcoins im Schnitt je Stunde:', float(LQ[:, [i for i in range(len(SY)) if i != BI]].sum(1).mean()))
ALT = LQ.copy()
ALT[:, BI] = False


def basket(t_idx, h):
    """Gleichgewichteter Korb aller liquiden Altcoins: Kauf zum Schluss der Stunde t, Verkauf h Stunden spaeter."""
    t_idx = t_idx[(t_idx + h < NH)]
    a, b = C[t_idx].astype(np.float64), C[t_idx + h].astype(np.float64)
    m = ALT[t_idx] & np.isfinite(b)
    g = np.where(m, b / a - 1, np.nan)
    with np.errstate(all='ignore'):
        return t_idx, np.nanmean(g, axis=1)


# ---------- A) Laufen Altcoins Bitcoin hinterher? ----------
allt = np.arange(1, NH - 25)
_, nxt = basket(allt, 1)
rb = RB[allt]
bins = [-1, -0.02, -0.01, -0.005, 0, 0.005, 0.01, 0.02, 1]
labels = ['BTC unter -2 %', '-2 bis -1 %', '-1 bis -0,5 %', '-0,5 bis 0 %', '0 bis +0,5 %', '+0,5 bis +1 %', '+1 bis +2 %', 'BTC ueber +2 %']
cat = pd.cut(rb, bins, labels=labels)
df = pd.DataFrame({'k': cat, 'n': nxt})
A = {}
for k, g in df.groupby('k', observed=True):
    A[str(k)] = dict(stunden=int(g.n.notna().sum()), altcoins_naechste_stunde_prozent=float(g.n.mean() * 100))
ok = np.isfinite(rb) & np.isfinite(nxt)
A['korrelation_btc_stunde_zu_altcoins_naechste_stunde'] = float(np.corrcoef(rb[ok], nxt[ok])[0, 1])
for thr, name in ((0.01, 'nach BTC-Stunde ueber +1 %'), (-0.01, 'nach BTC-Stunde unter -1 %')):
    ev = allt[(RB[allt] > thr) if thr > 0 else (RB[allt] < thr)]
    for h in (1, 4, 24):
        ti, g = basket(ev, h)
        A[f'Altcoin-Korb kaufen {name}, {h} h halten'] = dict(brutto=boot(g, DAY[ti]), netto=boot(net(g), DAY[ti]))
for h in (1, 4, 24):
    ti, g = basket(allt[::7], h)
    A[f'Vergleich: Altcoin-Korb zu jeder Zeit, {h} h halten'] = dict(brutto=boot(g, DAY[ti]), netto=boot(net(g), DAY[ti]))
RES['A_altcoins_folgen_btc'] = A
log('A fertig')

# ---------- B) Folgt Bitcoin den US-Aktien des Vortags? ----------
S = np.load(ST)
ss, so = [str(s) for s in S['syms']], S['off']
rows = []
for i, s in enumerate(ss):
    if s.endswith('.DE'):
        continue
    d, c = S['d'][so[i]:so[i + 1]].astype(np.int64), S['c'][so[i]:so[i + 1]].astype(np.float64)
    r = c[1:] / c[:-1] - 1
    rows.append(pd.Series(r[np.abs(r) < 0.5], index=d[1:][np.abs(r) < 0.5]))
mkt = pd.concat(rows, axis=1).median(axis=1).sort_index()
bx, by, bs, bd = [], [], [], []
for D, mr in mkt.items():
    dt = datetime.fromtimestamp(int(D) * 86400).replace(hour=16, minute=0, tzinfo=NY)
    H = int(dt.timestamp() // 3600) - T0 - 1          # Kerze, die um 16:00 New York endet
    if H - 24 < 0 or H + 24 >= NH or not np.isfinite(CB[[H - 24, H, H + 24]]).all():
        continue
    bx.append(mr); by.append(CB[H + 24] / CB[H] - 1); bs.append(CB[H] / CB[H - 24] - 1); bd.append(int(D))
bx, by, bs, bd = map(np.array, (bx, by, bs, bd))
B = dict(handelstage=int(len(bx)),
         korrelation_gleicher_tag=float(np.corrcoef(bx, bs)[0, 1]),
         korrelation_naechste_24h=float(np.corrcoef(bx, by)[0, 1]))
for name, m in (('nach Aktien-Tag ueber +1 %', bx > 0.01), ('nach Aktien-Tag im Plus', bx > 0), ('nach Aktien-Tag im Minus', bx < 0),
                ('nach Aktien-Tag unter -1 %', bx < -0.01), ('Vergleich: jeder Handelstag', np.ones(len(bx), bool))):
    B[f'BTC 24 h kaufen {name}'] = dict(brutto=boot(by[m], bd[m]), netto=boot(net(by[m]), bd[m]))
yrs = pd.to_datetime(bd * 86400, unit='s').year
B['korrelation_gleicher_tag_je_jahr'] = {int(y): float(np.corrcoef(bx[yrs == y], bs[yrs == y])[0, 1]) for y in np.unique(yrs)}
RES['B_btc_folgt_aktien'] = B
log('B fertig')

# ---------- C) Zinsentscheidungen der US-Notenbank ----------
evh = []
for ds in FOMC:
    dt = datetime.fromisoformat(ds + 'T14:00').replace(tzinfo=NY)
    evh.append(int(dt.timestamp() // 3600) - T0 - 1)   # Kerze, die um 14:00 New York endet = Kurs bei Bekanntgabe
evh = np.array([h for h in evh if 24 <= h < NH - 25])
base = []                                                # gleiche Uhrzeit an allen anderen Werktagen
for D in range(int((T0 + 48) // 24), int((T1 - 48) // 24)):
    dt = datetime.fromtimestamp(D * 86400).replace(hour=14, minute=0, tzinfo=NY)
    if dt.weekday() >= 5:
        continue
    h = int(dt.timestamp() // 3600) - T0 - 1
    if 24 <= h < NH - 25 and all(abs(h - e) > 48 for e in evh):
        base.append(h)
base = np.array(base)
Cx = {}
for h in (1, 4, 24):
    fe, fb = CB[evh + h] / CB[evh] - 1, CB[base + h] / CB[base] - 1
    Cx[f'{h} h nach Bekanntgabe'] = dict(
        fomc_bewegung_betrag_prozent=float(np.nanmean(np.abs(fe)) * 100), normal_bewegung_betrag_prozent=float(np.nanmean(np.abs(fb)) * 100),
        verhaeltnis=float(np.nanmean(np.abs(fe)) / np.nanmean(np.abs(fb))), fomc_richtung=boot(fe, DAY[evh]), normal_richtung=boot(fb, DAY[base]))
pre = CB[evh] / CB[evh - 24] - 1
Cx['24 h vor Bekanntgabe'] = dict(fomc=boot(pre, DAY[evh]), fomc_bewegung_betrag_prozent=float(np.nanmean(np.abs(pre)) * 100))
# Bot-artige Trades: Einstieg zu jeder Stunde, Stop -2 %, Ziel +4 % (auf Schlusskurse), spaetestens nach 24 h
ent = np.arange(1, NH - 25)
W = np.lib.stride_tricks.sliding_window_view(CB, 25)[ent]            # Kurs bei Einstieg + 24 folgende Stunden
P = W[:, 0]
rel = W[:, 1:] / P[:, None] - 1
hit = (rel <= -0.02) | (rel >= 0.04)
k = np.where(hit.any(1), hit.argmax(1), 23)
g = rel[np.arange(len(ent)), k]
okg = np.isfinite(g)
dist = np.min(np.abs(ent[:, None] - evh[None, :]), axis=1)
near = (dist <= 12) & okg
far = (dist > 48) & okg
Cx['Bot-artige Trades (Stop 2 %, Ziel 4 %, max. 24 h), Einstieg bis 12 h um den Termin'] = dict(netto=boot(net(g[near]), DAY[ent[near]]), schwankung_prozent=float(np.std(g[near]) * 100))
Cx['Bot-artige Trades, Einstieg mehr als 48 h vom Termin entfernt'] = dict(netto=boot(net(g[far]), DAY[ent[far]]), schwankung_prozent=float(np.std(g[far]) * 100))
Cx['termine'] = len(evh)
RES['C_zinsentscheidungen'] = Cx
log('C fertig')

# ---------- D) Ploetzliche Kursspruenge ----------
sig = pd.Series(RB).rolling(720, min_periods=240).std().shift(1).to_numpy()
Dd = {}
for name, m in (('nach Sprung nach oben (> 3 Std.-Abw.)', RB > 3 * sig), ('nach Sprung nach unten (< -3 Std.-Abw.)', RB < -3 * sig)):
    ev = np.flatnonzero(m & np.isfinite(sig))
    ev = ev[ev < NH - 25]
    Dd[name + ': Anzahl'] = int(len(ev))
    Dd[name + ': davon bis 2 h um eine Zinsentscheidung'] = int(sum(np.min(np.abs(evh - e)) <= 2 for e in ev))
    for h in (1, 4, 24):
        gb = CB[ev + h] / CB[ev] - 1
        Dd[f'{name}, BTC kaufen, {h} h halten'] = dict(brutto=boot(gb, DAY[ev]), netto=boot(net(gb), DAY[ev]))
    for h in (4, 24):
        ti, ga = basket(ev, h)
        Dd[f'{name}, Altcoin-Korb kaufen, {h} h halten'] = dict(brutto=boot(ga, DAY[ti]), netto=boot(net(ga), DAY[ti]))
for h in (1, 4, 24):
    gb = CB[allt + h] / CB[allt] - 1
    Dd[f'Vergleich: BTC zu jeder Stunde kaufen, {h} h halten'] = dict(brutto=boot(gb, DAY[allt]), netto=boot(net(gb), DAY[allt]))
RES['D_kursspruenge'] = Dd
# ---------- E) Zusammenhaenge fuer alles, was gerade trendet (Krypto) ----------
# Steigt ein Coin in 4 Stunden um mindestens 8 % ("trendet"), werden seine eng verwandten Coins gekauft
# (Korrelation der Stundenrenditen der letzten 30 Tage mindestens 0,7), die selbst noch hoechstens ein Drittel
# davon gestiegen sind. Frage: Ziehen sie nach? Vergleich: alle liquiden Coins zur selben Stunde.
LRET = np.full(C.shape, np.nan, np.float32)
with np.errstate(all='ignore'):
    LRET[1:] = np.log(C[1:].astype(np.float64) / C[:-1].astype(np.float64)).astype(np.float32)
ev_t, ev_j, ev_lead, ev_corr = [], [], [], []
dn_t, dn_j = [], []
d_first, d_last = (T0 + 24 * 31) // 24 + 1, (T1 - 25) // 24
for D in range(d_first, d_last):
    h0 = D * 24 - T0
    cols = np.flatnonzero(LQ[h0])
    if len(cols) < 10:
        continue
    X = LRET[h0 - 720:h0][:, cols].astype(np.float64)
    good = np.isfinite(X).sum(0) >= 600
    cols, X = cols[good], X[:, good]
    if len(cols) < 10:
        continue
    X = np.where(np.isfinite(X), X, 0.0)
    X -= X.mean(0)
    sd = X.std(0)
    keep = sd > 0
    cols, X, sd = cols[keep], X[:, keep], sd[keep]
    CORR = (X.T @ X) / len(X) / np.outer(sd, sd)
    np.fill_diagonal(CORR, 0)
    for t in range(h0, min(h0 + 24, NH - 25)):
        if t < 4:
            continue
        c_now, c_4 = C[t, cols].astype(np.float64), C[t - 4, cols].astype(np.float64)
        with np.errstate(all='ignore'):
            r4 = c_now / c_4 - 1
        liq_now = LQ[t, cols] & np.isfinite(r4)
        for li in np.flatnonzero(liq_now & (r4 >= 0.08)):
            cand = np.flatnonzero(liq_now & (CORR[li] >= 0.7) & (r4 <= r4[li] / 3))
            if len(cand):
                top = cand[np.argsort(-CORR[li, cand])[:3]]
                for j in top:
                    ev_t.append(t); ev_j.append(cols[j]); ev_lead.append(cols[li]); ev_corr.append(CORR[li, j])
        for li in np.flatnonzero(liq_now & (r4 <= -0.08)):          # Gegenrichtung: faellt der Partner hinterher?
            cand = np.flatnonzero(liq_now & (CORR[li] >= 0.7) & (r4 >= r4[li] / 3))
            if len(cand):
                for j in cand[np.argsort(-CORR[li, cand])[:3]]:
                    dn_t.append(t); dn_j.append(cols[j])
ev = pd.DataFrame({'t': ev_t, 'j': ev_j, 'lead': ev_lead, 'corr': ev_corr}).drop_duplicates(['t', 'j'])
dn = pd.DataFrame({'t': dn_t, 'j': dn_j}).drop_duplicates(['t', 'j'])
log('E: Nachzieh-Kandidaten', len(ev), '| Gegenrichtung', len(dn))
Ee = dict(kandidaten=int(len(ev)), anfuehrer=int(ev.lead.nunique()) if len(ev) else 0, tage=int(len(np.unique(DAY[ev.t]))) if len(ev) else 0)


def univ(t_idx, h):
    a, b = C[t_idx].astype(np.float64), C[t_idx + h].astype(np.float64)
    m = LQ[t_idx] & np.isfinite(b)
    with np.errstate(all='ignore'):
        return np.nanmean(np.where(m, b / a - 1, np.nan), axis=1)


for name, frame in (('verwandter Coin nach Anstieg des Anfuehrers', ev), ('verwandter Coin nach Absturz des Anfuehrers', dn)):
    if not len(frame):
        continue
    ti, jj = frame.t.to_numpy(), frame.j.to_numpy()
    for h in (4, 24):
        g = C[ti + h, jj].astype(np.float64) / C[ti, jj].astype(np.float64) - 1
        u = univ(ti, h)
        Ee[f'{name}: kaufen, {h} h halten'] = dict(brutto=boot(g, DAY[ti]), netto=boot(net(g), DAY[ti]),
                                                  vorsprung_gegen_alle_coins=boot(g - u, DAY[ti]))
if len(ev):
    yrs_e = pd.to_datetime((ev.t.to_numpy() + T0) * 3600, unit='s').year
    g24 = C[ev.t + 24, ev.j].astype(np.float64) / C[ev.t, ev.j].astype(np.float64) - 1
    Ee['netto_24h_je_jahr'] = {int(y): float(np.nanmean(net(g24[yrs_e == y])) * 100) for y in np.unique(yrs_e)}
    top_lead = ev.lead.value_counts().head(8)
    Ee['haeufigste_anfuehrer'] = {SY[k]: int(v) for k, v in top_lead.items()}
RES['E_verwandte_coins_ziehen_nach'] = Ee

# ---------- F) Dasselbe fuer Aktien (Tageskerzen) ----------
# Steigt eine Aktie an einem Tag um mindestens 5 %, werden ihre eng verwandten Aktien (Korrelation der letzten
# 60 Handelstage mindestens 0,6), die selbst hoechstens ein Drittel davon gestiegen sind, am naechsten Morgen
# zur Eroeffnung gekauft und spaetestens zum Schluss verkauft (max. 1 Tag). Kosten 0,1 % je Seite.
SC = 0.001
D_ = {}
for i, s in enumerate(ss):
    d = S['d'][so[i]:so[i + 1]].astype(np.int64)
    D_[s] = pd.DataFrame({'o': S['o'][so[i]:so[i + 1]].astype(np.float64), 'c': S['c'][so[i]:so[i + 1]].astype(np.float64)}, index=d)
OPN = pd.DataFrame({s: x.o for s, x in D_.items()}).sort_index()
CLS = pd.DataFrame({s: x.c for s, x in D_.items()}).sort_index()
RET = CLS.pct_change(fill_method=None)
RET = RET.where(RET.abs() < 0.5)
NXT = (CLS.shift(-1) / OPN.shift(-1) - 1)                      # naechster Tag: Eroeffnung -> Schluss
NXT = NXT.where(NXT.abs() < 0.5)
Ra, Na = RET.to_numpy(), NXT.to_numpy()
dates = RET.index.to_numpy()
fe_i, fe_j, fe_d = [], [], []
corr = None
for k in range(60, len(dates) - 1):
    if (k - 60) % 5 == 0:                                         # Korrelation woechentlich neu
        X = Ra[k - 60:k]
        good = np.isfinite(X).sum(0) >= 50
        Xg = np.where(np.isfinite(X[:, good]), X[:, good], 0.0)
        Xg = Xg - Xg.mean(0)
        sd = Xg.std(0)
        sd[sd == 0] = np.nan
        corr = (Xg.T @ Xg) / len(Xg) / np.outer(sd, sd)
        np.fill_diagonal(corr, 0)
        gidx = np.flatnonzero(good)
    r = Ra[k, gidx]
    okr = np.isfinite(r)
    for li in np.flatnonzero(okr & (r >= 0.05)):
        cand = np.flatnonzero(okr & (np.nan_to_num(corr[li]) >= 0.6) & (r <= r[li] / 3))
        for j in cand[np.argsort(-corr[li, cand])[:3]]:
            fe_i.append(k); fe_j.append(gidx[j]); fe_d.append(int(dates[k]))
fe = pd.DataFrame({'k': fe_i, 'j': fe_j, 'd': fe_d}).drop_duplicates(['k', 'j'])
Ff = dict(kandidaten=int(len(fe)))
if len(fe):
    g = Na[fe.k, fe.j]
    allm = np.nanmean(Na, axis=1)[fe.k]
    nets = (1 + g) * (1 - SC) / (1 + SC) - 1
    Ff['verwandte Aktie am naechsten Tag kaufen (Eroeffnung bis Schluss)'] = dict(brutto=boot(g, fe.d), netto=boot(nets, fe.d),
                                                                                   vorsprung_gegen_alle_aktien=boot(g - allm, fe.d))
    yrs_f = pd.to_datetime(fe.d.to_numpy() * 86400, unit='s').year
    Ff['netto_je_jahr'] = {int(y): float(np.nanmean(nets[yrs_f == y]) * 100) for y in np.unique(yrs_f)}
allg = Na[np.isfinite(Na)]
Ff['Vergleich: jede Aktie an jedem Tag (Eroeffnung bis Schluss)'] = dict(brutto_prozent=float(allg.mean() * 100),
                                                                        netto_prozent=float(np.mean((1 + allg) * (1 - SC) / (1 + SC) - 1) * 100))
RES['F_verwandte_aktien_ziehen_nach'] = Ff
log('E/F fertig')
RES['_meta'] = dict(stunden=int(NH), symbole=len(SY), kosten_je_seite=CS, fomc_termine=len(evh), sekunden=round(time.time() - t0))
json.dump(RES, open(os.path.join(OUT, 'zusammenhang.json'), 'w'), indent=1, default=float)


def fmt(v):
    if isinstance(v, dict) and 'mittel' in v:
        if v['mittel'] is None:
            return 'keine Daten'
        ci = v.get('ci')
        return f"{v['mittel']:+.2f}% (n={v['n']}" + (f", 95%: {ci[0]:+.2f} bis {ci[1]:+.2f}" if ci else '') + (f", im Plus {v['im_plus']:.0f}%" if 'im_plus' in v else '') + ')'
    if isinstance(v, dict):
        return ' | '.join(f'{k}: {fmt(x)}' for k, x in v.items())
    return f'{v:.3f}' if isinstance(v, float) and np.isfinite(v) else str(v)


for part, d in RES.items():
    print('\n==', part)
    for k, v in d.items():
        print(f'  {k}: {fmt(v)}')
