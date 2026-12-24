# Datenlager (Kursdaten für Tests)

Öffentliche Kursdaten und Jarvis' eigene Live-Aufzeichnung, damit Tests nicht jedes Mal neu laden müssen und in der Shell
(ohne GitHub Actions) ausgewertet werden können. Nur Kurse: keine Schlüssel, keine Depotdaten, kein Worker-Code.

Alle Zeiten `t` sind Millisekunden seit 1970 (UTC). Dateien sind CSV, gzip-komprimiert (`pandas.read_csv(pfad)` liest sie direkt).
Zeilenzahl, Zeitraum, Lücken, Größe und SHA-256 jeder Datei stehen in `MANIFEST.json`.

## Inhalt

| Datei | Inhalt | Spalten | Quelle |
|---|---|---|---|
| `binance/spot_1d_BTCUSDT.csv.gz`, `…ETHUSDT…` | Tageskerzen ab 17.08.2017 | t,o,h,l,c,v,qv,n | data.binance.vision |
| `binance/spot_5m_BTCUSDT_<Jahr>.csv.gz` | 5-Minuten-Kerzen BTCUSDT ab 08/2017, eine Datei je Jahr | t,o,h,l,c,v | data.binance.vision |
| `binance/futures_funding_<SYM>.csv.gz` | Finanzierungsraten der USDT-M-Perpetuals ab 09/2019 | t,rate | data.binance.vision |
| `binance/futures_metrics_1h_<SYM>.csv.gz` | offene Positionen und Long/Short-Verhältnisse, je volle Stunde | t,oi,oiv,tt_cnt,tt_sum,ls_cnt,taker | data.binance.vision |
| `kraken/btceur_1h_2013_2021.csv.gz` | Kraken BTC/EUR, Stundenkerzen 09/2013 bis 11/2021 | t,o,h,l,c,v,n | Datenbank, Export 18.12.2026 |
| `kraken/btceur_5m_2026.csv.gz` | Kraken BTC/EUR, 5-Minuten-Kerzen 01.01. bis 30.09.2026 | t,o,h,l,c,v | Datenbank, Export 18.12.2026 |
| `jarvis_live/btceur_5m_live.csv.gz` | Jarvis' eigene Aufzeichnung (Kraken-Kurse, 5 Minuten) ab 27.11.2026 | t,o,c,v | Datenbank (`trading_market`), Export 24.12.2026 |

Kürzel Futures-Kennzahlen: `oi` offene Positionen (Menge), `oiv` (Wert in USDT), `tt_cnt` und `tt_sum` Top-Trader-Long/Short-Verhältnis
(nach Konten bzw. Positionen), `ls_cnt` Long/Short-Verhältnis aller Konten, `taker` Taker-Kauf/Verkauf-Verhältnis.

## Wichtig beim Auswerten

- **Kein Vorgriff:** Bei Kerzen ist `t` der Beginn. Ein Wert darf erst nach Ende der Kerze benutzt werden (Einstieg frühestens zur nächsten Eröffnung).
  Bei den Futures-Kennzahlen ist `t` der Zeitpunkt, zu dem Binance den Wert veröffentlicht hat.
- **USDT ist nicht EUR.** Die Binance-Reihen sind Ersatz für BTC/EUR bei Kraken: Richtung und Schwankung ähneln sich, Preise und Spreads nicht.
  Ergebnisse auf diesen Daten brauchen eine Gegenprobe auf den Kraken-Reihen (2026) oder den Live-Daten.
- **Lücken** stehen im Manifest (früh bei Kraken viele, weil damals nicht in jeder Stunde gehandelt wurde; Binance hat wenige Wartungslücken).
  Zwischen 01.10. und 27.11.2026 gibt es keine Kraken-Aufzeichnung in der Datenbank (Lücke zwischen `kraken/btceur_5m_2026` und `jarvis_live`).
- **Neu seit 2025:** Binance liefert Spot-Zeiten in Mikrosekunden; die Dateien hier sind bereits auf Millisekunden umgerechnet.
- Nicht kopiert: `kraken_btc_eur_5m` in der Datenbank hat 878.614 Zeilen (09/2013 bis 09/2026). Ein Vollexport kostet rund 0,9 Mio. gelesene Zeilen
  (Tageslimit 5 Mio.); nur bei Bedarf, in Stücken über mehrere Tage und mit Schlüssel-Seitenwechsel (`WHERE timestamp > ? ORDER BY timestamp LIMIT 2000`, nie mit OFFSET).
  Auch `MIN` und `MAX` nicht in einer Abfrage zusammen auf dieser Tabelle verwenden (das liest alle Zeilen), sondern `ORDER BY timestamp LIMIT 1` auf- und absteigend.

## Neu laden

Workflow `.github/workflows/daten-laden.yml` (nur auf diesem Branch): lädt die Binance-Dateien neu (bis gestern) und erneuert das Manifest.
Auslöser: Push, der `tools/scanner/daten_laden.py`, `daten_manifest.py` oder die Workflow-Datei ändert. Programmtest ohne Netz:
`python tools/scanner/daten_laden.py --selftest`. Die Jarvis-Live-Datei wird nicht automatisch erneuert; sie entsteht durch gezielten Export aus `trading_market`
(Seiten à 2.000 Zeilen, Lesekosten = Zeilenzahl).
