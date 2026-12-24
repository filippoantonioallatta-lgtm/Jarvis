#!/usr/bin/env python3
"""Datenlager: laedt oeffentliche Kursdaten von data.binance.vision (nur lesen) und legt sie als komprimierte
CSV-Dateien ab. Kein Zugriff auf D1, keine Schluessel, nichts am Bot.

Inhalt (Binance, USDT-Paare; ab 2025 liefert Binance Spot-Zeiten in Mikrosekunden, sie werden auf Millisekunden gebracht):
  spot_1d_<SYM>.csv.gz              Tageskerzen BTCUSDT, ETHUSDT ab 08/2017                (t,o,h,l,c,v,qv,n)
  spot_5m_BTCUSDT_<Jahr>.csv.gz     5-Minuten-Kerzen BTCUSDT ab 08/2017, eine Datei je Jahr  (t,o,h,l,c,v)
  futures_funding_<SYM>.csv.gz      Finanzierungsraten der USDT-M-Perpetuals, Monatsdateien (Binance hat sie ab 01/2020)  (t,rate)
  futures_metrics_1h_<SYM>.csv.gz   offene Positionen und Long/Short-Verhaeltnisse: je volle Stunde die Zeile mit create_time = hh:00:00
                                    (t,oi,oiv,tt_cnt,tt_sum,ls_cnt,taker), soweit Binance sie anbietet
Alle Zeiten t: Millisekunden seit 1970 (UTC). gzip mit mtime=0: gleiche Daten ergeben dieselbe Datei.

Aufruf:  python daten_laden.py <ausgabeordner> [teile]      teile: 1d,5m,funding,metrics (Standard: alle)
         python daten_laden.py --selftest                    Programmtest mit erfundenen Daten, ohne Netz
"""
import io, os, sys, csv, gzip, json, time, zipfile, hashlib, tempfile, datetime as dt
from concurrent.futures import ThreadPoolExecutor

BASE = 'https://data.binance.vision/data/'
SYMS = ('BTCUSDT', 'ETHUSDT')
SPOT_START = (2017, 8)
FUT_START = (2019, 9)
METRICS_START = dt.date(2020, 1, 1)
STEP = {'1d': 86_400_000, '5m': 300_000, '1h': 3_600_000}
FEHLER = []
S = None


def today_utc():
    return dt.datetime.now(dt.timezone.utc).date()


def fetch(url):
    """Bytes der Datei, None bei 404. Wiederholt bei Netzfehlern; endgueltige Fehler landen in FEHLER."""
    for k in range(5):
        try:
            r = S.get(url, timeout=60)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            return r.content
        except Exception as e:
            if k == 4:
                FEHLER.append(f'{url}: {e}')
                return None
            time.sleep(2 + 3 * k)


def zip_text(b):
    z = zipfile.ZipFile(io.BytesIO(b))
    return z.read(z.namelist()[0]).decode()


def norm_ms(ts):
    ts = int(ts)
    return ts // 1000 if ts > 10 ** 14 else ts


def num(s):
    """Zahl als Text ohne ueberfluessige Nullen: '100.10000000' -> '100.1', '0.00000000' -> '0'."""
    s = s.strip()
    if '.' in s:
        s = s.rstrip('0').rstrip('.')
    return '0' if s == '-0' else s


def months_until_now(start):
    """(Jahr, Monat) von start bis zum letzten vollen Monat; dazu der laufende Monat getrennt."""
    t = today_utc()
    cur = (t.year, t.month)
    y, m = start
    out = []
    while (y, m) < cur:
        out.append((y, m))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out, cur


def days_of(y, m, until):
    d = dt.date(y, m, 1)
    while d.month == m and d <= until:
        yield d
        d += dt.timedelta(days=1)


def klines(sym, interval, cols, start):
    """Spot-Kerzen: Monatsdateien, bei fehlender juengster Monatsdatei und im laufenden Monat Tagesdateien bis gestern."""
    months, cur = months_until_now(start)
    gestern = today_utc() - dt.timedelta(days=1)

    def month_job(ym):
        y, m = ym
        b = fetch(f'{BASE}spot/monthly/klines/{sym}/{interval}/{sym}-{interval}-{y}-{m:02d}.zip')
        if b is not None:
            return parse_klines(zip_text(b), cols)
        if ym in months[-2:]:
            rows = []
            for d in days_of(y, m, gestern):
                bb = fetch(f'{BASE}spot/daily/klines/{sym}/{interval}/{sym}-{interval}-{d.isoformat()}.zip')
                if bb is not None:
                    rows += parse_klines(zip_text(bb), cols)
            return rows
        return []

    def cur_job():
        rows = []
        for d in days_of(cur[0], cur[1], gestern):
            bb = fetch(f'{BASE}spot/daily/klines/{sym}/{interval}/{sym}-{interval}-{d.isoformat()}.zip')
            if bb is not None:
                rows += parse_klines(zip_text(bb), cols)
        return rows

    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(month_job, months))
    rows = [r for part in res for r in part] + cur_job()
    return dedupe(rows)


def parse_klines(text, cols):
    out = []
    for line in text.splitlines():
        p = line.split(',')
        if not p or not p[0].strip().isdigit():
            continue
        out.append([norm_ms(p[0])] + [num(p[i]) for i in cols])
    return out


def dedupe(rows):
    seen = {}
    for r in rows:
        seen.setdefault(r[0], r)
    return [seen[t] for t in sorted(seen)]


def funding(sym):
    months, _ = months_until_now(FUT_START)

    def job(ym):
        y, m = ym
        b = fetch(f'{BASE}futures/um/monthly/fundingRate/{sym}/{sym}-fundingRate-{y}-{m:02d}.zip')
        if b is None:
            return []
        out = []
        for line in zip_text(b).splitlines():
            p = line.split(',')
            if p and p[0].strip().isdigit():
                out.append([int(p[0]), num(p[-1])])
        return out

    with ThreadPoolExecutor(6) as ex:
        res = list(ex.map(job, months))
    return dedupe([r for part in res for r in part])


METRIC_COLS = [('oi', 'sum_open_interest'), ('oiv', 'sum_open_interest_value'),
               ('tt_cnt', 'count_toptrader_long_short_ratio'), ('tt_sum', 'sum_toptrader_long_short_ratio'),
               ('ls_cnt', 'count_long_short_ratio'), ('taker', 'sum_taker_long_short_vol_ratio')]


def metrics(sym):
    gestern = today_utc() - dt.timedelta(days=1)
    tage = []
    d = METRICS_START
    while d <= gestern:
        tage.append(d)
        d += dt.timedelta(days=1)

    def job(d):
        b = fetch(f'{BASE}futures/um/daily/metrics/{sym}/{sym}-metrics-{d.isoformat()}.zip')
        if b is None:
            return []
        rows = list(csv.reader(io.StringIO(zip_text(b))))
        if not rows:
            return []
        hdr = rows[0]
        if hdr and hdr[0].strip() == 'create_time':
            idx = {h.strip(): i for i, h in enumerate(hdr)}
            body = rows[1:]
        else:
            idx = {h: i + 2 for i, (_, h) in enumerate(METRIC_COLS)}
            body = rows
        last = {}
        for r in body:
            try:
                t = dt.datetime.strptime(r[0].strip(), '%Y-%m-%d %H:%M:%S').replace(tzinfo=dt.timezone.utc)
            except Exception:
                continue
            ms = int(t.timestamp()) * 1000
            if ms % 3_600_000:                      # nur volle Stunden: der Wert, der zu diesem Zeitpunkt veroeffentlicht wurde
                continue
            last[ms] = [num(r[idx[h]]) if h in idx and idx[h] < len(r) else '' for _, h in METRIC_COLS]
        return [[k] + v for k, v in sorted(last.items())]

    with ThreadPoolExecutor(16) as ex:
        res = list(ex.map(job, tage))
    return dedupe([r for part in res for r in part])


def write_gz(path, header, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    buf = io.StringIO()
    buf.write(header + '\n')
    for r in rows:
        buf.write(','.join(str(x) for x in r) + '\n')
    with open(path, 'wb') as f:
        with gzip.GzipFile(filename='', mode='wb', fileobj=f, mtime=0, compresslevel=9) as g:
            g.write(buf.getvalue().encode())


def raster(ts, step):
    """(Luecken, fehlende Takte, groesste Luecke in fehlenden Takten, Zeilen mehr als 1 s neben dem Raster).
    Eine Luecke ist ein Abstand ab 1,5 Takten; der Raster beginnt bei 1970 (Funding liegt bis zu 47 ms daneben und zaehlt nicht)."""
    fehl = [round((b - a) / step) - 1 for a, b in zip(ts, ts[1:]) if b - a > 1.5 * step]
    abseits = sum(1 for t in ts if abs((t + step // 2) % step - step // 2) > 1000)
    return len(fehl), sum(fehl), (max(fehl) if fehl else 0), abseits


def pruefen(name, rows, step=None):
    """Kurzbericht: Zeilen, Zeitraum, Luecken gegenueber dem erwarteten Abstand."""
    if not rows:
        return f'{name}: LEER'
    ts = [r[0] for r in rows]
    s = f'{name}: {len(rows)} Zeilen, {dt.datetime.fromtimestamp(ts[0] / 1000, dt.timezone.utc):%Y-%m-%d %H:%M} bis {dt.datetime.fromtimestamp(ts[-1] / 1000, dt.timezone.utc):%Y-%m-%d %H:%M}'
    if step:
        n, fehl, gross, abseits = raster(ts, step)
        s += f', Luecken {n} (fehlende Kerzen/Werte {fehl}, groesste Luecke {gross})' + (f', {abseits} Zeilen neben dem Raster' if abseits else '')
    return s


def main(out, teile):
    global S
    import requests
    S = requests.Session()
    ad = requests.adapters.HTTPAdapter(pool_connections=32, pool_maxsize=32)
    S.mount('https://', ad)
    berichte = []
    t0 = time.time()
    if '1d' in teile:
        for sym in SYMS:
            r = klines(sym, '1d', (1, 2, 3, 4, 5, 7, 8), SPOT_START)
            write_gz(f'{out}/spot_1d_{sym}.csv.gz', 't,o,h,l,c,v,qv,n', r)
            berichte.append(pruefen(f'spot_1d_{sym}', r, STEP['1d']))
            print(berichte[-1], f'({time.time() - t0:.0f}s)', flush=True)
    if '5m' in teile:
        r = klines('BTCUSDT', '5m', (1, 2, 3, 4, 5), SPOT_START)
        jahre = {}
        for x in r:
            jahre.setdefault(dt.datetime.fromtimestamp(x[0] / 1000, dt.timezone.utc).year, []).append(x)
        for j, rows in sorted(jahre.items()):
            write_gz(f'{out}/spot_5m_BTCUSDT_{j}.csv.gz', 't,o,h,l,c,v', rows)
        berichte.append(pruefen('spot_5m_BTCUSDT (alle Jahre)', r, STEP['5m']))
        print(berichte[-1], f'({time.time() - t0:.0f}s)', flush=True)
    if 'funding' in teile:
        for sym in SYMS:
            r = funding(sym)
            write_gz(f'{out}/futures_funding_{sym}.csv.gz', 't,rate', r)
            berichte.append(pruefen(f'futures_funding_{sym}', r, 28_800_000))
            print(berichte[-1], f'({time.time() - t0:.0f}s)', flush=True)
    if 'metrics' in teile:
        for sym in SYMS:
            r = metrics(sym)
            write_gz(f'{out}/futures_metrics_1h_{sym}.csv.gz', 't,' + ','.join(k for k, _ in METRIC_COLS), r)
            berichte.append(pruefen(f'futures_metrics_1h_{sym}', r, STEP['1h']))
            print(berichte[-1], f'({time.time() - t0:.0f}s)', flush=True)
    os.makedirs(out, exist_ok=True)
    with open(f'{out}/LADEBERICHT.txt', 'w', encoding='utf-8') as f:
        f.write('Ladebericht (data.binance.vision), ' + dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC') + '\n')
        f.write('\n'.join(berichte) + '\n')
        f.write(f'Endgueltige Abruffehler: {len(FEHLER)}\n')
        for e in FEHLER[:40]:
            f.write('  ' + e + '\n')
    print('Abruffehler:', len(FEHLER), flush=True)
    # Pflichtteile: ohne sie ist der Lauf fehlgeschlagen
    bad = [b for b in berichte if b.endswith('LEER')]
    if bad or FEHLER and len(FEHLER) > 20:
        print('FEHLGESCHLAGEN:', bad, len(FEHLER), flush=True)
        sys.exit(1)


# ---------------------------------------------------------------- Programmtest ohne Netz
def selftest():
    global S, fetch, today_utc
    heute = dt.date(2026, 12, 24)
    today_utc = lambda: heute
    import re

    def zipit(name, text):
        b = io.BytesIO()
        with zipfile.ZipFile(b, 'w') as z:
            z.writestr(name, text)
        return b.getvalue()

    def fake(url):
        m = re.search(r'/(spot|futures/um)/(monthly|daily)/(klines|fundingRate|metrics)/(\w+)/(?:(\w+)/)?', url)
        if not m:
            return None
        kind, per, what, sym, iv = m.groups()
        d = re.search(r'(\d{4})-(\d{2})(?:-(\d{2}))?\.zip', url)
        y, mo, dd = int(d.group(1)), int(d.group(2)), d.group(3)
        if (y, mo) < (2025, 11):
            return None
        if per == 'monthly' and (y, mo) == (2026, 11) and what == 'klines' and iv == '5m':
            return None                                        # fehlende juengste Monatsdatei -> Tagesdateien
        if what == 'klines':
            step = STEP[iv]
            if per == 'monthly':
                a = dt.datetime(y, mo, 1, tzinfo=dt.timezone.utc)
                b = dt.datetime(y + (mo == 12), mo % 12 + 1, 1, tzinfo=dt.timezone.utc)
            else:
                a = dt.datetime(y, mo, int(dd), tzinfo=dt.timezone.utc)
                b = a + dt.timedelta(days=1)
            rows = []
            t = int(a.timestamp()) * 1000
            while t < int(b.timestamp()) * 1000:
                ts = t * 1000 if y >= 2025 else t              # ab 2025 Mikrosekunden
                rows.append(f'{ts},100.10000000,101.00000000,99.50000000,100.50000000,12.34500000,{ts},1240.5,77,6.1,600.2,0')
                t += step
            hdr = 'open_time,open,high,low,close,volume,close_time,quote_volume,count,tb,tq,ignore\n' if y >= 2026 else ''
            return zipit('x.csv', hdr + '\n'.join(rows) + '\n')
        if what == 'fundingRate':
            a = dt.datetime(y, mo, 1, tzinfo=dt.timezone.utc)
            rows = [f'{int(a.timestamp()) * 1000 + k * 28_800_000},8,0.00010000' for k in range(90)]
            return zipit('x.csv', 'calc_time,funding_interval_hours,last_funding_rate\n' + '\n'.join(rows) + '\n')
        if what == 'metrics':
            a = dt.datetime(y, mo, int(dd), tzinfo=dt.timezone.utc)
            rows = [f'{(a + dt.timedelta(minutes=5 * (k + 1))):%Y-%m-%d %H:%M:%S},{sym},1000.5,2000000.25,1.5,1.6,1.7,0.9' for k in range(288)]
            return zipit('x.csv', 'create_time,symbol,sum_open_interest,sum_open_interest_value,count_toptrader_long_short_ratio,sum_toptrader_long_short_ratio,count_long_short_ratio,sum_taker_long_short_vol_ratio\n' + '\n'.join(rows) + '\n')
        return None

    fetch = fake
    g = globals()
    g['SPOT_START'] = (2025, 11)
    g['FUT_START'] = (2025, 11)
    g['METRICS_START'] = dt.date(2026, 12, 20)
    out = tempfile.mkdtemp()
    import types
    fake_requests = types.SimpleNamespace(Session=lambda: types.SimpleNamespace(mount=lambda *a: None),
                                          adapters=types.SimpleNamespace(HTTPAdapter=lambda **k: None))
    sys.modules['requests'] = fake_requests
    main(out, ('1d', '5m', 'funding', 'metrics'))
    fails = []

    def lesen(p):
        return gzip.decompress(open(os.path.join(out, p), 'rb').read()).decode().splitlines()

    d1 = lesen('spot_1d_BTCUSDT.csv.gz')
    # 2025-11-01 bis 2026-12-23 = 418 Tage
    exp = (dt.date(2026, 12, 23) - dt.date(2025, 11, 1)).days + 1
    if len(d1) - 1 != exp:
        fails.append(f'1d Zeilen {len(d1) - 1} erwartet {exp}')
    if d1[1].split(',')[0] != str(int(dt.datetime(2025, 11, 1, tzinfo=dt.timezone.utc).timestamp()) * 1000):
        fails.append('1d erste Zeit (Mikrosekunden nicht auf Millisekunden gebracht?) ' + d1[1])
    if d1[1].split(',')[1:] != ['100.1', '101', '99.5', '100.5', '12.345', '1240.5', '77']:
        fails.append('1d Zahlen ' + d1[1])
    f5 = sorted(f for f in os.listdir(out) if f.startswith('spot_5m_BTCUSDT_'))
    if f5 != ['spot_5m_BTCUSDT_2025.csv.gz', 'spot_5m_BTCUSDT_2026.csv.gz']:
        fails.append(f'5m Dateien {f5}')
    n5 = sum(len(lesen(f)) - 1 for f in f5)
    exp5 = exp * 288
    if n5 != exp5:
        fails.append(f'5m Zeilen {n5} erwartet {exp5} (Tagesdateien-Ersatz fuer Nov 2026 und Dezember 2026?)')
    fu = lesen('futures_funding_BTCUSDT.csv.gz')
    fts = [int(x.split(',')[0]) for x in fu[1:]]
    if fts != sorted(set(fts)) or len(fts) < 1100:              # 13 Monate je 90 Zeilen, Ueberlappungen werden entfernt
        fails.append(f'funding {len(fts)} (sortiert/eindeutig?)')
    me = lesen('futures_metrics_1h_BTCUSDT.csv.gz')
    if len(me) - 1 != 4 * 24 or me[1].split(',')[1:] != ['1000.5', '2000000.25', '1.5', '1.6', '1.7', '0.9']:
        fails.append(f'metrics {len(me) - 1} {me[1]}')
    print('SELFTEST', 'OK' if not fails else 'FEHLER ' + '; '.join(fails))
    sys.exit(0 if not fails else 1)


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        selftest()
    elif len(sys.argv) >= 2:
        main(sys.argv[1], tuple((sys.argv[2] if len(sys.argv) > 2 else '1d,5m,funding,metrics').split(',')))
    else:
        print(__doc__)
