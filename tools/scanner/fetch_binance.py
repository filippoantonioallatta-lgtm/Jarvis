#!/usr/bin/env python3
"""Laedt 1h-Kerzen aller USDT-Paare aus dem oeffentlichen Binance-Archiv (data.binance.vision),
auch von Coins, die inzwischen nicht mehr gehandelt werden (weniger Schoenfaerberei im Test).
Ergebnis: <out>/binance_1h.npz mit aneinandergehaengten Reihen und Startindizes je Symbol.
Nur fuer den Papier-Test, schreibt nichts in D1."""
import io, os, re, sys, json, time, zipfile, threading
import concurrent.futures as cf
import numpy as np, pandas as pd, requests

OUT = sys.argv[1] if len(sys.argv) > 1 else 'out'
FIRST, LAST = '2021-01', '2026-11'
LIST = 'https://s3-ap-northeast-1.amazonaws.com/data.binance.vision'
BASE = 'https://data.binance.vision/'
os.makedirs(OUT, exist_ok=True)
_tl = threading.local()


def get(url, params=None, tries=5):
    if not hasattr(_tl, 's'):
        _tl.s = requests.Session()
        _tl.s.headers['User-Agent'] = 'jarvis-paper-scanner-test'
    for i in range(tries):
        try:
            r = _tl.s.get(url, params=params, timeout=90)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            return r
        except Exception:
            if i == tries - 1:
                raise
            time.sleep(3 * (i + 1))


def s3_list(prefix):
    keys, pres, marker = [], [], ''
    while True:
        x = get(LIST, {'delimiter': '/', 'prefix': prefix, 'marker': marker}).text
        k = re.findall(r'<Key>([^<]+)</Key>', x)
        p = [q for q in re.findall(r'<Prefix>([^<]+)</Prefix>', x) if q != prefix]
        keys += k
        pres += p
        if '<IsTruncated>true</IsTruncated>' not in x:
            break
        nm = re.findall(r'<NextMarker>([^<]+)</NextMarker>', x)
        marker = nm[0] if nm else (k[-1] if k else p[-1])
    return keys, pres


t0 = time.time()
_, pres = s3_list('data/spot/monthly/klines/')
syms = sorted(p.rstrip('/').split('/')[-1] for p in pres)
usdt = [s for s in syms if s.endswith('USDT')]
bases = {s[:-4] for s in usdt}
STABLE = {'USDC', 'BUSD', 'TUSD', 'USDP', 'PAX', 'DAI', 'FDUSD', 'USDS', 'UST', 'SUSD', 'EUR', 'GBP', 'AUD', 'BRL',
          'TRY', 'RUB', 'NGN', 'UAH', 'PLN', 'RON', 'ZAR', 'IDRT', 'BIDR', 'BVND', 'AEUR', 'EURI', 'USDE', 'PYUSD',
          'XUSD', 'BFUSD', 'USD1', 'PAXG', 'XAUT', 'USDSB', 'BKRW', 'JPY', 'ARS', 'MXN', 'COP', 'CZK'}


def keep(s):
    b = s[:-4]
    if not b or b in STABLE:
        return False
    for suf in ('UP', 'DOWN', 'BULL', 'BEAR'):
        if b.endswith(suf) and (b[:-len(suf)] in bases or b == suf):
            return False
    return True


cands = [s for s in usdt if keep(s)]
print(f'{len(syms)} Symbole im Archiv, {len(usdt)} USDT-Paare, {len(cands)} Kandidaten', flush=True)


def months_of(sym):
    keys, _ = s3_list(f'data/spot/monthly/klines/{sym}/1h/')
    out = []
    for k in keys:
        m = re.search(r'-1h-(\d{4}-\d{2})\.zip$', k)
        if m and FIRST <= m.group(1) <= LAST:
            out.append(k)
    return sym, sorted(out)


with cf.ThreadPoolExecutor(24) as ex:
    jobs = [j for j in ex.map(months_of, cands) if j[1]]
nfiles = sum(len(k) for _, k in jobs)
print(f'{len(jobs)} Symbole mit Daten {FIRST}..{LAST}, {nfiles} Monatsdateien ({time.time() - t0:.0f}s)', flush=True)


def load_month(key):
    r = get(BASE + key)
    if r is None:
        return None
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        raw = z.read(z.namelist()[0])
    df = pd.read_csv(io.BytesIO(raw), header=None, usecols=[0, 1, 2, 3, 4, 7, 10])
    df = df[pd.to_numeric(df[0], errors='coerce').notna()].astype(float)
    t = df[0].to_numpy()
    t = np.where(t > 1e14, t / 1000.0, t)          # ab 2025 Mikrosekunden statt Millisekunden
    return np.column_stack([np.floor(t / 3.6e6), df[[1, 2, 3, 4, 7, 10]].to_numpy()])


def load_symbol(job):
    sym, keys = job
    parts = [p for p in map(load_month, keys) if p is not None and len(p)]
    if not parts:
        return sym, None
    a = np.concatenate(parts)
    a = a[np.argsort(a[:, 0], kind='stable')]
    a = a[np.r_[True, np.diff(a[:, 0]) > 0]]
    return sym, a


cols = {k: [] for k in ('t', 'o', 'h', 'l', 'c', 'qv', 'tbq')}
names, offs, kept, dropped, n = [], [0], 0, 0, 0
with cf.ThreadPoolExecutor(32) as ex:
    for sym, a in ex.map(load_symbol, jobs):
        n += 1
        if a is None or len(a) < 24 * 60:
            dropped += 1
            continue
        day = (a[:, 0] // 24).astype(np.int64)
        _, inv = np.unique(day, return_inverse=True)
        dqv = np.bincount(inv, weights=a[:, 5])
        med30 = pd.Series(dqv).rolling(30, min_periods=20).median().max()
        if not np.isfinite(med30) or med30 < 1e6:   # nie handelbar (unter 1 Mio. USDT Tagesumsatz)
            dropped += 1
            continue
        names.append(sym)
        for i, k in enumerate(('t', 'o', 'h', 'l', 'c', 'qv', 'tbq')):
            cols[k].append(a[:, i].astype(np.int32 if k == 't' else np.float32))
        offs.append(offs[-1] + len(a))
        kept += 1
        if n % 50 == 0:
            print(f'  {n}/{len(jobs)} Symbole verarbeitet ({time.time() - t0:.0f}s)', flush=True)

np.savez_compressed(os.path.join(OUT, 'binance_1h.npz'), syms=np.array(names), off=np.array(offs, np.int64),
                    **{k: np.concatenate(v) for k, v in cols.items()})
meta = {'quelle': 'data.binance.vision spot monthly klines 1h', 'von': FIRST, 'bis': LAST, 'symbole': kept,
        'verworfen': dropped, 'zeilen': int(offs[-1]), 'sekunden': round(time.time() - t0)}
json.dump(meta, open(os.path.join(OUT, 'binance_meta.json'), 'w'), indent=1)
print(meta, flush=True)
