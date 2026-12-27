#!/usr/bin/env python3
"""Papier-Test 27.12.2026 (Wochenrunde): Ereignis-Regel "Kauf nach Kurssprung" von Jarvis (live seit v9, 22.12.2026)
auf ungesehenen 5-Minuten-Kerzen. Nur Lesen und Rechnen, am Bot wird dadurch nichts geaendert.

Hypothese H6 (Ideen-Speicher 6): Die live laufende Regel bringt nach Kosten im Schnitt Gewinn je Trade.

Vorab festgelegt (vor dem Rechnen; nach dem Lauf nicht aendern):
  Daten     : Binance BTCUSDT 5-Minuten-Kerzen aus dem Datenlager (daten/binance/spot_5m_BTCUSDT_<Jahr>.csv.gz).
              Zeitstempel auf das 5-Minuten-Raster gerundet. Fehlende Kerzen (Binance-Ausfaelle) werden mit dem letzten
              Schlusskurs aufgefuellt und markiert: Auf markierten Kerzen wird nichts entschieden, ein Ausstieg faellt auf die
              Eroeffnung der ersten echten Kerze danach. Signale nur, wenn im 60-Std.-Fenster hoechstens 5 % der Kerzen
              aufgefuellt sind und in der letzten Stunde keine.
  Fenster   : TEST = Einstiegsentscheidungen 17.08.2017 (nach 60 Std. Anlauf) bis 31.12.2025. 2026 ist ausgeschlossen
              (dort wurde die Regel vorab getestet). 2021-2025 wurde schon einmal mit Stundenkerzen und reinem 24-Std.-Halten
              angesehen (ohne Anpassung von Parametern); 2017-2020 ist fuer die Ereignis-Regel ganz neu.
              Teilzeitraeume: T1 2017-08..2019-12, T2 2020-01..2022-12, T3 2023-01..2025-12 (nach Entscheidungszeit).
  Regel     : wie im Worker v11 (eventStep, shockCheck, Stop/Ziel, 24 Std.); entschieden wird zum Schluss jeder 5-Min.-Kerze:
              r1 = Schluss / Schluss vor 12 Kerzen - 1 (1 Std.); sd = Standardabweichung (Grundgesamtheit) der 707
              ueberlappenden 1-Std.-Renditen davor (60-Std.-Fenster wie die 719 Kraken-Kerzen im Worker);
              Schwelle = max(3*sd, 1,5 %). Kurssprung: r1 > Schwelle, Kurssturz: r1 < -Schwelle. Dieselbe Richtung innerhalb
              von 60 Min. nach der letzten erkannten Bewegung zaehlt nicht neu (lastShock, unabhaengig von der Position).
              Kauf bei neuem Kurssprung ohne offene Position, zur Eroeffnung der naechsten Kerze.
              Ausstieg, gepruefte Reihenfolge wie im Worker: (1) 24 Std. um, (2) neuer Kurssturz = Schutzverkauf,
              (3) Stop -2 % bzw. Ziel +4 % auf den Depotwert inkl. Kaufkosten (Schluss / (Einstieg*(1+Schlupf)*(1+Gebuehr)) - 1);
              Ausfuehrung zur Eroeffnung der naechsten Kerze. Ergebnis in % je Trade (Einsatz egal).
              Vereinfachungen: Verlustsperren (10 EUR/Tag, 30 EUR/Woche bei 50 EUR Einsatz) und die 2-Std.-Kaufpause vor
              Zinsentscheidungen sind nicht nachgebildet; entschieden wird alle 5 Minuten statt jede Minute.
  Kosten    : je Seite 0,25 % Gebuehr + 0,10 % Schlupf (= 0,35 %, wie Jarvis). Gegenprobe 0,80 % + 0,10 % (= 0,9 %).
              Ergebnis je Trade = Aus*(1-Schlupf)*(1-Gebuehr) / (Ein*(1+Schlupf)*(1+Gebuehr)) - 1.
  Kriterien (alle bei 0,35 % im TEST-Fenster, sonst "nicht bestanden"):
   K1  mindestens 300 Trades
   K2  Durchschnitt je Trade nach Kosten > 0
   K3  untere Grenze des 95-%-Intervalls > 0 (Bootstrap, 10.000 Ziehungen von UTC-Tagen mit Zuruecklegen)
   K4  besser als Zufall: Durchschnitt ueber dem 95-%-Quantil der Mittelwerte von 1.000 Zufallsziehungen mit gleich vielen
       Einstiegen (Einstieg zu zufaelligen Kerzen im TEST-Fenster, gleiche Ausstiegsregeln und Kosten)
   K5  Durchschnitt nach Kosten > 0 in mindestens 2 der 3 Teilzeitraeume
  Bei 0,9 % wird nur berichtet.
  Info (kein Kriterium; keine Regelaenderung auf diesen Daten): Durchschnitt vor Kosten, Ausstiegsgruende, Jahre,
  Trefferquote, Variante ohne Schutzverkauf, Gegenprobe Kraken BTC/EUR 5m Jan.-Sep. 2026 gegen Binance im selben Zeitraum,
  Signale und Trades in Jarvis' Live-Aufzeichnung 27.11.-24.12.2026 zum Abgleich mit den echten Ereignis-Trades.
  Erwartung vorab: eher negativ (Vorab-Tests: ca. -0,07 % je Trade mit Stundenkerzen und 24 Std. Halten 2021-2026,
  ca. -0,7 bis -0,8 % mit 5-Min.-Kerzen 2026, jeweils nach 0,35 % je Seite).
  NACHTRAG 27.12.2026, nach Lauf 52083731173, aber VOR dem Ansehen seiner Ergebnisse: Der Worker verkauft jede offene
  Position auch bei einer MA-7/25-Kreuzung nach unten auf 5-Min.-Kerzen ("if(sig==='sell'&&s.qty>0)"), also auch
  Ereignis-Trades. Live belegt am 24.12.2026: Ereignis-Kauf 15:13 UTC, Verkauf 17:56 UTC "MA 7 kreuzt MA 25 nach unten".
  Das stand nicht in der Regelbeschreibung. Deshalb zwei Varianten mit denselben Kriterien K1-K5 und Kosten:
   B "wie live" (Hauptvariante): zusaetzlich Ausstieg (4) MA 7 < MA 25, nachdem eine Kerze vorher MA 7 >= MA 25 war
     (Schlusskurse bis zur Entscheidungskerze, wie signal() im Worker), geprueft nach Stop/Ziel wie im Worker.
   A "wie dokumentiert": ohne MA-Verkauf (= Lauf 52083731173; die Zahlen muessen sich exakt wiederholen).
  Entscheidung (vorab): B besteht -> nichts aendern. B nicht, A besteht -> der MA-Verkauf bei Ereignis-Trades ist ein Fehler
  mit Schaden: Worker so aendern, dass MA-Verkaeufe nur MA-Positionen schliessen (nach Simulator-Test). Beide nicht ->
  nichts am Worker aendern (der Ereignis-Handel laeuft auf Wunsch des Nutzers, die Auto-Bremse greift live), Ergebnis und
  Abweichung dem Nutzer berichten.
Aufruf: python ereignis_test.py <ausgabeordner>        python ereignis_test.py --selftest   (synthetische Kurse, Programmtest)
"""
import os, sys, json, hashlib
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DATEN = os.path.join(HERE, 'daten')
STEP, HOUR, H24 = 300_000, 3_600_000, 86_400_000
WIN, NR = 720, 707                 # 719 fertige Kerzen + aktuelle; 707 ueberlappende 1-Std.-Renditen fuer sd
K_SD, FLOOR = 3.0, 0.015
STOP, TAKE = 0.02, 0.04
FILL_MAX = 36                      # hoechstens 5 % aufgefuellte Kerzen im 60-Std.-Fenster
COST = {'0,35 %': (0.0025, 0.001), '0,9 %': (0.008, 0.001)}
MAIN = '0,35 %'
TEST = ('2017-08-17', '2026-01-01')
PARTS = [('T1 2017-08..2019-12', '2017-08-17', '2020-01-01'),
         ('T2 2020-01..2022-12', '2020-01-01', '2023-01-01'),
         ('T3 2023-01..2025-12', '2023-01-01', '2026-01-01')]
YEARS = [(str(y), f'{y}-01-01', f'{y + 1}-01-01') for y in range(2017, 2026)]
N_BOOT, N_POOL, N_RAND, SEED = 10_000, 20_000, 1_000, 20261227
MIN_TRADES = 300


def ms(d):
    return int(pd.Timestamp(d, tz='UTC').value // 1_000_000)


def berlin(t):
    return pd.Timestamp(int(t), unit='ms', tz='UTC').tz_convert('Europe/Berlin').strftime('%d.%m.%Y %H:%M')


def utc(t):
    return pd.Timestamp(int(t), unit='ms', tz='UTC').strftime('%Y-%m-%d %H:%M')


def read(paths):
    df = pd.concat([pd.read_csv(p) for p in paths], ignore_index=True)
    df['t'] = (df['t'].astype('int64') + STEP // 2) // STEP * STEP
    n0 = len(df)
    df = df.sort_values('t', kind='stable').drop_duplicates('t', keep='last').reset_index(drop=True)
    return df, n0 - len(df)


def dedup(sig, t):
    """lastShock im Worker: dieselbe Richtung binnen 60 Min. nach der letzten erkannten Bewegung zaehlt nicht neu."""
    ns = np.zeros(len(sig), np.int8)
    ld, lt = 0, -(1 << 62)
    for i in np.flatnonzero(sig):
        d = int(sig[i])
        if d == ld and t[i] - lt < HOUR:
            continue
        ns[i] = d
        ld, lt = d, int(t[i])
    return ns


class Serie:
    """5-Minuten-Reihe auf vollem Raster mit Signalen wie im Worker."""

    def __init__(self, df, name):
        self.name = name
        t0, t1 = int(df['t'].iloc[0]), int(df['t'].iloc[-1])
        self.t = np.arange(t0, t1 + STEP, STEP, dtype=np.int64)
        g = df.set_index('t')[['o', 'c']].reindex(self.t)
        self.filled = g['c'].isna().to_numpy()
        self.c = g['c'].ffill().to_numpy(float)
        self.o = np.where(self.filled, self.c, g['o'].to_numpy(float))
        self.N = N = len(self.t)
        idx = np.where(self.filled, N, np.arange(N))
        self.nxt = np.minimum.accumulate(idx[::-1])[::-1]       # erste echte Kerze ab i
        s = pd.Series(self.c)
        r12 = s / s.shift(12) - 1.0
        sd = r12.rolling(NR, min_periods=NR).std(ddof=0).shift(1).to_numpy()
        self.r1 = r12.to_numpy()
        self.thr = np.maximum(K_SD * sd, FLOOR)                  # NaN bleibt NaN
        f = pd.Series(self.filled.astype(np.int32))
        wf = f.rolling(WIN, min_periods=WIN).sum().to_numpy()
        rf = f.rolling(13, min_periods=13).sum().to_numpy()
        self.valid = ~np.isnan(self.thr) & ~np.isnan(self.r1) & (wf <= FILL_MAX) & (rf == 0)
        sig = np.zeros(N, np.int8)
        sig[self.valid & (self.r1 > self.thr)] = 1
        sig[self.valid & (self.r1 < -self.thr)] = -1
        self.sig, self.ns = sig, dedup(sig, self.t)
        a7, b25 = s.rolling(7).mean(), s.rolling(25).mean()             # signal() im Worker: MA 7 und MA 25 der Schlusskurse
        self.ma_sell = ((a7.shift(1) >= b25.shift(1)) & (a7 < b25)).to_numpy()

    def trade(self, e, fee, slip, prot=True, ma=False):
        t, c, o, filled, ns, N, mas = self.t, self.c, self.o, self.filled, self.ns, self.N, self.ma_sell
        P = o[e]
        k = (1 + slip) * (1 + fee)
        lo, hi = P * k * (1 - STOP), P * k * (1 + TAKE)
        tend = t[e] + H24 - STEP           # Entscheidung zum Schluss von j: t[j] + STEP - t[e] >= 24 Std.
        j = e
        why = None
        while j < N:
            if not filled[j]:
                if t[j] >= tend:
                    why = '24h'
                    break
                if prot and ns[j] == -1:
                    why = 'schutz'
                    break
                cj = c[j]
                if cj <= lo:
                    why = 'stop'
                    break
                if cj >= hi:
                    why = 'ziel'
                    break
                if ma and mas[j]:
                    why = 'ma'
                    break
            j += 1
        if why is None or j + 1 >= N:
            return None
        x = int(self.nxt[j + 1])
        if x >= N:
            return None
        X = o[x]
        net = X * (1 - slip) * (1 - fee) / (P * k) - 1.0
        return j, x, why, float(P), float(X), float(net), float(X / P - 1.0)

    def rule(self, a, b, fee, slip, prot=True, keep_open=False, ma=False):
        u0, u1 = np.searchsorted(self.t, [a, b])
        out, free = [], u0
        for u in np.flatnonzero(self.ns[u0:u1] == 1) + u0:
            if u < free:
                continue
            e = int(self.nxt[u + 1]) if u + 1 < self.N else self.N
            r = self.trade(e, fee, slip, prot, ma) if e < self.N else None
            if r is None:
                if keep_open and e < self.N:
                    out.append({'tu': int(self.t[u]), 'te': int(self.t[e]), 'tx': None, 'P': float(self.o[e]), 'X': None,
                                'why': 'offen', 'net': None, 'gross': None})
                break
            j, x, why, P, X, net, gross = r
            out.append({'tu': int(self.t[u]), 'te': int(self.t[e]), 'tx': int(self.t[x]), 'P': P, 'X': X, 'why': why,
                        'net': net, 'gross': gross})
            free = j + 1
        return out

    def pool(self, a, b, fee, slip, n, rng, ma=False):
        u0, u1 = np.searchsorted(self.t, [a, b])
        cand = np.flatnonzero(self.valid[u0:u1]) + u0
        res = []
        for u in rng.choice(cand, size=n, replace=True):
            if u + 1 >= self.N:
                continue
            e = int(self.nxt[u + 1])
            if e >= self.N:
                continue
            r = self.trade(e, fee, slip, True, ma)
            if r is not None:
                res.append(r[5])
        return np.array(res)

    def shocks(self, a, b, d):
        u0, u1 = np.searchsorted(self.t, [a, b])
        return np.flatnonzero(self.ns[u0:u1] == d) + u0


def boot_ci(tu, net, rng, B=N_BOOT):
    day = np.asarray(tu, np.int64) // H24
    _, inv = np.unique(day, return_inverse=True)
    sums = np.bincount(inv, weights=net)
    cnt = np.bincount(inv).astype(float)
    D = len(sums)
    m = np.empty(B)
    for s in range(0, B, 1000):
        k = min(1000, B - s)
        idx = rng.integers(0, D, size=(k, D))
        m[s:s + k] = sums[idx].sum(1) / cnt[idx].sum(1)
    return float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5)), D


def summ(tr, rng=None):
    tr = [x for x in tr if x['net'] is not None]
    if not tr:
        return {'n': 0}
    net = np.array([x['net'] for x in tr])
    gross = np.array([x['gross'] for x in tr])
    pos, neg = net[net > 0].sum(), -net[net < 0].sum()
    d = {'n': len(tr), 'mean': float(net.mean()), 'median': float(np.median(net)), 'gross_mean': float(gross.mean()),
         'hit': float((net > 0).mean()), 'sum_eur_bei_50': float(net.sum() * 50), 'pf': float(pos / neg) if neg > 0 else None,
         'hold_h': float(np.mean([(x['tx'] - x['te']) / HOUR for x in tr]))}
    why = {}
    for x in tr:
        why.setdefault(x['why'], []).append(x['net'])
    d['why'] = {k: {'n': len(v), 'mean': float(np.mean(v))} for k, v in sorted(why.items())}
    if rng is not None and len(tr) >= 2:
        lo, hi, D = boot_ci([x['tu'] for x in tr], net, rng)
        d['ci95'] = [lo, hi]
        d['tage'] = D
    return d


def by(tr, edges, rng):
    return {nm: summ([x for x in tr if ms(a) <= x['tu'] < ms(b)], rng) for nm, a, b in edges}


def p(x, nd=2):
    return 'n/a' if x is None else f'{x * 100:+.{nd}f} %'.replace('.', ',')


def sha(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        h.update(f.read())
    return h.hexdigest()


VARIANTS = [('B wie live (mit MA-Verkauf)', True), ('A wie dokumentiert (ohne MA-Verkauf)', False)]


def kriterien(g, teile, q95):
    K = {'K1': g['n'] >= MIN_TRADES, 'K2': g['n'] > 0 and g['mean'] > 0, 'K3': 'ci95' in g and g['ci95'][0] > 0,
         'K4': g['n'] > 0 and g['mean'] > q95,
         'K5': sum(1 for v in teile.values() if v['n'] and v['mean'] > 0) >= 2}
    return {k: bool(v) for k, v in K.items()}


def show(nm, g):
    ci = g.get('ci95', [None, None])
    print(f"  Kosten {nm} je Seite: {g['n']} Trades, Durchschnitt {p(g.get('mean'), 3)} nach Kosten (vor Kosten {p(g.get('gross_mean'), 3)}), "
          f"95-%-Intervall {p(ci[0], 3)} bis {p(ci[1], 3)} ({g.get('tage')} Tage), Median {p(g.get('median'), 3)}, "
          f"Trefferquote {g.get('hit', 0) * 100:.1f} %, Profit-Faktor {g.get('pf') if g.get('pf') is None else round(g['pf'], 2)}, "
          f"Summe bei 50 EUR {g.get('sum_eur_bei_50', 0):+.2f} EUR, Haltedauer {g.get('hold_h', 0):.1f} Std.", flush=True)
    if g['n']:
        print('    Ausstiege: ' + ', '.join(f"{k} {v['n']} ({p(v['mean'])})" for k, v in g['why'].items()))


def main(out):
    os.makedirs(out, exist_ok=True)
    R = {'stand': '2026-12-27', 'hypothese': 'H6: Kauf nach Kurssprung (Jarvis v11) nach Kosten im Plus',
         'kriterien': {'K1': f'n >= {MIN_TRADES}', 'K2': 'Durchschnitt > 0', 'K3': 'untere 95-%-Grenze > 0 (Tages-Cluster)',
                       'K4': 'Durchschnitt > 95-%-Quantil Zufall', 'K5': 'mind. 2 von 3 Teilzeitraeumen > 0'},
         'varianten': {}}
    files = [os.path.join(DATEN, 'binance', f'spot_5m_BTCUSDT_{y}.csv.gz') for y in range(2017, 2027)]
    R['dateien'] = {os.path.relpath(f, HERE): sha(f) for f in files}
    df, dup = read(files)
    B = Serie(df, 'Binance BTCUSDT 5m')
    a, b = ms(TEST[0]), ms(TEST[1])
    u0, u1 = np.searchsorted(B.t, [a, b])
    R['daten'] = {'kerzen': int(len(df)), 'doppelt_nach_runden': int(dup), 'raster': int(B.N),
                  'aufgefuellt_im_test': int(B.filled[u0:u1].sum()), 'gueltig_im_test': int(B.valid[u0:u1].sum()),
                  'erste_gueltige': utc(B.t[np.argmax(B.valid)]),
                  'spruenge_test': int(len(B.shocks(a, b, 1))), 'stuerze_test': int(len(B.shocks(a, b, -1))),
                  'ma_verkaufssignale_test': int(B.ma_sell[u0:u1].sum())}
    print(f"Daten: {len(df)} Kerzen, Raster {B.N}, im TEST aufgefuellt {R['daten']['aufgefuellt_im_test']}, "
          f"erste gueltige Entscheidung {R['daten']['erste_gueltige']} UTC", flush=True)
    print(f"Neue Kurssprung-Signale im TEST: {R['daten']['spruenge_test']}, Kurssturz-Signale: {R['daten']['stuerze_test']}, "
          f"MA-7/25-Verkaufssignale: {R['daten']['ma_verkaufssignale_test']}", flush=True)
    fee, slip = COST[MAIN]
    for vn, ma in VARIANTS:
        V = R['varianten'][vn] = {}
        print(f"\n=== Variante {vn} ===")
        for nm, (fe, sl) in COST.items():
            rng = np.random.default_rng(SEED)
            tr = B.rule(a, b, fe, sl, ma=ma)
            V[nm] = {'gesamt': summ(tr, rng), 'teile': by(tr, PARTS, rng), 'jahre': by(tr, YEARS, rng)}
            show(nm, V[nm]['gesamt'])
            print('    Teilzeitraeume: ' + ' | '.join(f"{k}: {v['n']} Trades, {p(v.get('mean'), 3)}" for k, v in V[nm]['teile'].items()))
            print('    Jahre: ' + ' | '.join(f"{k}: {v['n']}, {p(v.get('mean'))}" for k, v in V[nm]['jahre'].items()))
        rng = np.random.default_rng(SEED + 1)
        pool = B.pool(a, b, fee, slip, N_POOL, rng, ma=ma)
        n = V[MAIN]['gesamt']['n']
        means = np.array([rng.choice(pool, size=n, replace=True).mean() for _ in range(N_RAND)]) if n else np.array([np.nan])
        V['zufall'] = {'pool_n': int(len(pool)), 'pool_mean': float(pool.mean()), 'pool_hit': float((pool > 0).mean()),
                       'q95_mittel_n': float(np.percentile(means, 95)), 'q05_mittel_n': float(np.percentile(means, 5)),
                       'anteil_zufall_besser': float((means >= V[MAIN]['gesamt'].get('mean', np.nan)).mean())}
        print(f"  Zufalls-Einstiege (gleiche Ausstiege, {MAIN}): {len(pool)} Faelle, Durchschnitt {p(pool.mean(), 3)}, "
              f"95-%-Quantil der Mittelwerte bei {n} Einstiegen {p(V['zufall']['q95_mittel_n'], 3)}", flush=True)
        rng = np.random.default_rng(SEED)
        V['info_ohne_schutzverkauf'] = summ(B.rule(a, b, fee, slip, prot=False, ma=ma), rng)
        g = V['info_ohne_schutzverkauf']
        print(f"  Info ohne Schutzverkauf ({MAIN}): {g['n']} Trades, {p(g.get('mean'), 3)} (Intervall {p(g.get('ci95', [None])[0], 3)} bis {p(g.get('ci95', [None, None])[1], 3)})")
        V['urteil'] = kriterien(V[MAIN]['gesamt'], V[MAIN]['teile'], V['zufall']['q95_mittel_n'])
        V['bestanden'] = bool(all(V['urteil'].values()))
        print('  Kriterien: ' + ', '.join(f"{k} {'ja' if v else 'nein'}" for k, v in V['urteil'].items()) +
              f" -> {'BESTANDEN' if V['bestanden'] else 'NICHT BESTANDEN'}", flush=True)
    bB, bA = (R['varianten'][vn]['bestanden'] for vn, _ in VARIANTS)
    R['entscheidung'] = ('B besteht: nichts aendern' if bB else
                         'B nicht, A besteht: MA-Verkauf bei Ereignis-Trades ist ein Fehler mit Schaden -> Worker anpassen' if bA else
                         'beide nicht bestanden: Worker nicht aendern, Ergebnis und Abweichung berichten')
    print('\nEntscheidung nach vorab festgelegter Regel: ' + R['entscheidung'], flush=True)

    # Gegenprobe Kraken BTC/EUR 2026 (gesehen) gegen Binance im selben Zeitraum
    kf = os.path.join(DATEN, 'kraken', 'btceur_5m_2026.csv.gz')
    dk, _ = read([kf])
    Kr = Serie(dk, 'Kraken BTC/EUR 5m 2026')
    ka, kb = int(max(Kr.t[np.argmax(Kr.valid)], B.t[np.argmax(B.valid)])), ms('2026-10-01')
    sk, sb = Kr.shocks(ka, kb, 1), B.shocks(ka, kb, 1)
    tk, tb = Kr.t[sk], B.t[sb]
    match = int(sum(1 for x in tk if len(tb) and np.min(np.abs(tb - x)) <= 30 * 60000))
    G = R['gegenprobe_2026'] = {'fenster': [utc(ka), utc(kb)], 'datei': {os.path.relpath(kf, HERE): sha(kf)},
                                'spruenge_kraken': int(len(sk)), 'spruenge_binance': int(len(sb)), 'kraken_mit_binance_30min': match}
    print(f"\nGegenprobe {utc(ka)} bis {utc(kb)} ({MAIN}): Sprung-Signale Kraken {len(sk)}, Binance {len(sb)}, "
          f"davon Kraken mit Binance-Signal binnen 30 Min.: {match}")
    for vn, ma in VARIANTS:
        rng = np.random.default_rng(SEED)
        gk, gb = summ(Kr.rule(ka, kb, fee, slip, ma=ma), rng), summ(B.rule(ka, kb, fee, slip, ma=ma), rng)
        G[vn] = {'kraken': gk, 'binance': gb}
        print(f"  {vn}: Kraken BTC/EUR {gk['n']} Trades, {p(gk.get('mean'), 3)} (Intervall {p(gk.get('ci95', [None])[0], 3)} bis "
              f"{p(gk.get('ci95', [None, None])[1], 3)}); Binance {gb['n']} Trades, {p(gb.get('mean'), 3)}", flush=True)

    # Jarvis' Live-Aufzeichnung: Signale und Trades zum Abgleich mit den echten Ereignis-Trades
    lf = os.path.join(DATEN, 'jarvis_live', 'btceur_5m_live.csv.gz')
    dl, _ = read([lf])
    L = Serie(dl, 'Jarvis live (Kraken)')
    la, lb = int(L.t[0]), int(L.t[-1]) + STEP
    sh = [{'berlin': berlin(L.t[i]), 'richtung': 'Sprung' if L.ns[i] > 0 else 'Sturz', 'kurs': float(L.c[i]),
           'r1': float(L.r1[i]), 'schwelle': float(L.thr[i])} for i in np.flatnonzero(L.ns)]
    R['live'] = {'datei': {os.path.relpath(lf, HERE): sha(lf)}, 'fenster': [berlin(la), berlin(lb)], 'signale': sh}
    print(f"\nLive-Aufzeichnung {berlin(la)} bis {berlin(lb)} (Berliner Zeit): {len(sh)} neue Signale")
    for s_ in sh:
        print(f"  {s_['berlin']} {s_['richtung']} Kurs {s_['kurs']:.1f}, 1 Std. {p(s_['r1'])} (Schwelle {p(s_['schwelle'])})")
    for vn, ma in VARIANTS:
        tl = L.rule(la, lb, fee, slip, keep_open=True, ma=ma)
        R['live'][vn] = [{'signal': berlin(x['tu']), 'ein': berlin(x['te']), 'kurs_ein': x['P'],
                          'aus': berlin(x['tx']) if x['tx'] else None, 'kurs_aus': x['X'], 'grund': x['why'],
                          'netto': x['net']} for x in tl]
        print(f"  Trades {vn}:")
        for x in R['live'][vn]:
            print(f"    Signal {x['signal']}, Kauf {x['ein']} zu {x['kurs_ein']:.1f}, "
                  + (f"Verkauf {x['aus']} zu {x['kurs_aus']:.1f} ({x['grund']}, {p(x['netto'])})" if x['aus'] else 'noch offen am Ende der Datei'))

    with open(os.path.join(out, 'ereignis.json'), 'w') as f:
        json.dump(R, f, indent=1, ensure_ascii=False)
    print('\nGeschrieben: ' + os.path.join(out, 'ereignis.json'))


# ---------------- Programmtest mit synthetischen Kursen ----------------
def _series(path_after, t0='2020-01-01', gap=None):
    n0 = 800
    c = [100.0 * (1 + 0.0002 * np.sin(i / 5.0)) for i in range(n0)]
    base = c[-1]
    c += [base * (1 + 0.0027 * (k + 1)) for k in range(12)]     # Sprung: +3,24 % in 1 Std., Signal bei k = 5 (+1,62 %)
    c += [base * x for x in path_after]
    t = np.arange(len(c), dtype=np.int64) * STEP + ms(t0)
    o = [c[0]] + c[:-1]
    df = pd.DataFrame({'t': t, 'o': o, 'c': c})
    if gap:
        df = df.drop(index=range(gap[0], gap[1])).reset_index(drop=True)
    return Serie(df, 'synth'), n0, base


def selftest():
    fee, slip = COST[MAIN]
    k = (1 + slip) * (1 + fee)
    a, b = ms('2019-01-01'), ms('2021-01-01')
    # A: Ziel
    S, n0, base = _series([1.0324 + 0.001 * i for i in range(80)])
    assert np.flatnonzero(S.ns)[0] == n0 + 5 and not (S.ns == -1).any(), ('Signal A', np.flatnonzero(S.ns))
    tr = S.rule(a, b, fee, slip)
    assert len(tr) == 1 and tr[0]['why'] == 'ziel', tr
    P = S.o[n0 + 6]
    assert abs(P - base * 1.0162) < 1e-9 and tr[0]['te'] == S.t[n0 + 6]
    j = next(i for i in range(n0 + 6, S.N) if S.c[i] >= P * k * 1.04)
    assert tr[0]['tx'] == S.t[j + 1] and abs(tr[0]['X'] - S.o[j + 1]) < 1e-9
    assert abs(tr[0]['net'] - (S.o[j + 1] * (1 - slip) * (1 - fee) / (P * k) - 1)) < 1e-12
    # B: Stop (langsamer Rueckgang, kein Kurssturz-Signal)
    S, n0, base = _series([1.0324 - (1.0324 - 0.99) * (i + 1) / 48 for i in range(48)] + [0.99] * 100)
    tr = S.rule(a, b, fee, slip)
    assert len(tr) == 1 and tr[0]['why'] == 'stop' and not (S.ns[n0 + 6:] == -1).any(), tr
    P = S.o[n0 + 6]
    j = next(i for i in range(n0 + 6, S.N) if S.c[i] <= P * k * 0.98)
    assert tr[0]['tx'] == S.t[j + 1]
    # B2: wie live mit MA-Verkauf: der Rueckgang kreuzt MA 7 unter MA 25, bevor der Stop greift
    trm = S.rule(a, b, fee, slip, ma=True)
    jm = next(i for i in range(n0 + 6, S.N) if S.ma_sell[i])
    assert len(trm) == 1 and trm[0]['why'] == 'ma' and trm[0]['tx'] == S.t[jm + 1] and trm[0]['tx'] < tr[0]['tx'], (trm, jm)
    cc = S.c
    assert all((np.mean(cc[i - 7:i]) >= np.mean(cc[i - 25:i])) and (np.mean(cc[i - 6:i + 1]) < np.mean(cc[i - 24:i + 1])) for i in [jm])
    assert not S.ma_sell[n0:n0 + 12].any()            # waehrend des Sprungs kein MA-Verkauf
    # C: Schutzverkauf bei schnellem Kurssturz; ohne Schutzverkauf 24 Std.
    S, n0, base = _series([1.0324] * 24 + [1.02, 1.0066] + [1.0066] * 400)
    tr = S.rule(a, b, fee, slip)
    assert len(tr) == 1 and tr[0]['why'] == 'schutz' and tr[0]['tx'] == S.t[n0 + 12 + 25 + 1], (tr, n0)
    tr = S.rule(a, b, fee, slip, prot=False)
    assert len(tr) == 1 and tr[0]['why'] == '24h' and tr[0]['tx'] - tr[0]['te'] == H24, tr
    # D: 24 Std. genau, danach kein weiterer Kauf ohne neues Signal; flacher Verlauf loest keinen MA-Verkauf aus
    S, n0, base = _series([1.0324] * 400)
    for m_ in (False, True):
        tr = S.rule(a, b, fee, slip, ma=m_)
        assert len(tr) == 1 and tr[0]['why'] == '24h' and tr[0]['tx'] - tr[0]['te'] == H24, (m_, tr)
    # E: lastShock - dieselbe Richtung binnen 60 Min. zaehlt nicht, danach wieder
    sg = np.zeros(40, np.int8)
    sg[[0, 6, 11, 12, 20, 25]] = 1
    sg[[13]] = -1
    ns = dedup(sg, np.arange(40, dtype=np.int64) * STEP)
    assert list(np.flatnonzero(ns)) == [0, 12, 13, 20], np.flatnonzero(ns)   # 6, 11 binnen 60 Min.; 12 genau 60 Min. spaeter; 13 andere Richtung; 25 binnen 60 Min. nach 20
    # F: Datenluecke waehrend der Position: Ausstieg zur ersten echten Kerze danach, danach 60 Std. keine Signale
    S, n0, base = _series([1.0324] * 30 + [1.08] * 400, gap=(800 + 12 + 10, 800 + 12 + 60))
    tr = S.rule(a, b, fee, slip)
    assert len(tr) == 1 and tr[0]['why'] == 'ziel' and tr[0]['X'] == base * 1.08, tr
    gi = np.flatnonzero(S.filled)
    assert len(gi) == 50 and not S.valid[gi[0]:gi[0] + 700].any()
    # G: Bootstrap mit gleichen Werten ergibt ein Intervall der Breite 0
    lo, hi, D = boot_ci([0, 1, H24, 2 * H24], np.array([0.01] * 4), np.random.default_rng(1), B=2000)
    assert abs(lo - 0.01) < 1e-12 and abs(hi - 0.01) < 1e-12 and D == 3
    # H: Kostenformel
    assert abs(104 * 0.999 * 0.9975 / (100 * 1.001 * 1.0025) - 1 - 0.0327454) < 1e-6   # +4 % vor Kosten -> ca. +3,27 % nach 0,35 % je Seite
    print('Selbsttest bestanden (A Ziel, B Stop, B2 MA-Verkauf, C Schutzverkauf/24 Std., D 24 Std., E lastShock, F Datenluecke, G Bootstrap, H Kosten)')


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--selftest':
        selftest()
    else:
        main(sys.argv[1] if len(sys.argv) > 1 else 'res')
