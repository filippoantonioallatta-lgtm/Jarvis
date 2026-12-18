#!/usr/bin/env python3
"""Kurzbericht aus scorecard.csv und ergebnis.json (eines Ausgabeordners)."""
import sys, json
import pandas as pd

D = sys.argv[1]
sc = pd.read_csv(f'{D}/scorecard.csv')
r = json.load(open(f'{D}/ergebnis.json'))
pd.set_option('display.width', 260)
pd.set_option('display.max_columns', 30)
pd.set_option('display.max_colwidth', 60)
m = r['meta']
print('Modus', m.get('modus'), '| Symbole', m['symbole'], '| Test ab', m.get('test_ab'), '| Kosten je Seite', m['kosten_je_seite'])
cols = ['signal', 'lern_n', 'lern_treffer', 'lern_netto', 'lern_ci_lo', 'test_n', 'test_treffer', 'test_netto', 'test_ci_lo', 'test_ci_hi', 'test_brutto']
print('\n== Ausbrueche, Formationen, Vergleiche ==')
print(sc[sc.gruppe != 'Kerzenmuster'][cols].round(2).to_string(index=False))
k = sc[sc.gruppe == 'Kerzenmuster']
print(f'\n== Kerzenmuster: {len(k)} Varianten; im Lernzeitraum netto > 0: {(k.lern_netto > 0).sum()}, '
      f'im Testzeitraum netto > 0: {(k.test_netto > 0).sum()}, beide > 0: {((k.lern_netto > 0) & (k.test_netto > 0)).sum()}')
print('Beste 12 nach Lernzeitraum (mind. 300 Trades):')
print(k[k.lern_n >= 300].sort_values('lern_netto', ascending=False).head(12)[cols].round(2).to_string(index=False))
print('Hoechste Trefferquote im Testzeitraum (mind. 300 Trades):')
print(k[k.test_n >= 300].sort_values('test_treffer', ascending=False).head(6)[cols].round(2).to_string(index=False))
print('\n== Auswahl nach Lernzeitraum ==', len(r['auswahl']))
if r['auswahl']:
    print(pd.DataFrame(r['auswahl']).round(2).to_string(index=False))
print('\n== Scanner-Simulation im Testzeitraum (max. 4 Positionen zu 100 EUR) ==')
rows = []
for key, v in r.items():
    if (key.startswith('scanner_') or key.startswith('zufall_')) and v:
        rows.append(dict(lauf=key, **{x: v[x] for x in ('trades', 'treffer', 'netto_je_trade', 'summe_eur', 'eur_je_tag',
                                                         'tage_im_plus', 'max_rueckgang_eur', 'bester_tag', 'schlechtester_tag')}))
if rows:
    print(pd.DataFrame(rows).round(2).to_string(index=False))
for key, v in r.items():
    if key.startswith('scanner_') and v and key.endswith('_mittel'):
        print(key, 'je Jahr (EUR):', {y: round(e, 1) for y, e in v['je_jahr'].items()})
print('\nMarkt kaufen und halten im Testzeitraum (%):', r.get('markt_halten_prozent'))
