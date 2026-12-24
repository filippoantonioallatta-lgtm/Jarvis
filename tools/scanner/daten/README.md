# Datenlager (Kursdaten für Tests)

Öffentliche Kursdaten und Jarvis' eigene Live-Aufzeichnung an einem Ort, damit Tests nicht jedes Mal neu laden müssen und in der
Shell (ohne GitHub Actions) ausgewertet werden können. Nur Kurse: keine Schlüssel, keine Depot- oder Handelsdaten, kein Worker-Code.

Alle Zeiten `t` sind Millisekunden seit 1970 (UTC). Die Dateien sind CSV, gzip-komprimiert (`pandas.read_csv(pfad)` liest sie direkt).
Zeilenzahl, Zeitraum, Lücken, leere Felder, Größe und SHA-256 jeder Datei stehen in `MANIFEST.json` (vom Workflow erzeugt).

## Inhalt (Stand 24.12.2026)

| Datei | Inhalt und Spalten | Zeitraum | Zeilen |
|---|---|---|---|
| `binance/spot_1d_BTCUSDT`, `…_ETHUSDT` | Tageskerzen: t,o,h,l,c,v,qv,n | 17.08.2017 – 23.12.2026 | je 3.416, lückenlos |
| `binance/spot_5m_BTCUSDT_<Jahr>` | 5-Minuten-Kerzen: t,o,h,l,c,v (eine Datei je Jahr) | 17.08.2017 04:00 – 23.12.2026 | 982.057, 33 Lücken (1.703 Kerzen) |
| `binance/futures_funding_<SYM>` | Finanzierungsrate je 8 Stunden: t,rate | 01.01.2020 – 30.11.2026 | je 7.578, lückenlos |
| `binance/futures_metrics_1h_<SYM>` | Kennzahlen je volle Stunde: t,oi,oiv,tt_cnt,tt_sum,ls_cnt,taker | BTC 01.09.2020 – 22.12.2026, ETH 01.12.2021 – 22.12.2026 | 55.250 / 44.339 |
| `kraken/btceur_1h_2013_2021` | Kraken BTC/EUR, Stundenkerzen: t,o,h,l,c,v,n | 10.09.2013 – 22.11.2021 | 70.629, 265 Lücken |
| `kraken/btceur_5m_2026` | Kraken BTC/EUR, 5-Minuten-Kerzen: t,o,h,l,c,v | 01.01. – 30.09.2026 | 78.614, 7 Lücken (10 Kerzen) |
| `kraken/<coin>eur_1h_2026` | Kraken-EUR-Paare ADA, DOGE, DOT, ETH, LINK, LTC, SOL, XRP, Stundenkerzen aus 5-Minuten-Kerzen: t,o,h,l,c,v,n | 01.01. – 31.03.2026 | je 2.160, lückenlos |
| `jarvis_live/btceur_5m_live` | Jarvis' eigene Aufzeichnung (Kraken-Kurse): t,o,c,v | 27.11.2026 22:00 – 24.12.2026 03:25 | 7.554, lückenlos, 4 ohne Volumen |

Quellen: Binance-Dateien von data.binance.vision (öffentlich, nur lesen); Kraken-Dateien und Live-Datei aus der Jarvis-Datenbank
(Export 18.12. bzw. 24.12.2026, Live-Datei aus altem Export plus neuen Zeilen, 101 überlappende Zeilen identisch). Die Kraken-Dateien
und die erste Fassung der Live-Datei lagen bis dahin auf dem Branch `analysis-export`, der nicht mehr gebraucht wird.

Kennzahlen: `oi` offene Positionen (in BTC bzw. ETH), `oiv` deren Wert in USDT, `tt_cnt` und `tt_sum` Top-Trader-Long/Short-Verhältnis
(nach Konten bzw. Positionen), `ls_cnt` Long/Short-Verhältnis aller Konten, `taker` Taker-Kauf/Verkauf-Verhältnis.

## Eigenheiten der Daten (alle im Manifest nachzählbar)

- **Binance-Ausfälle:** größte Lücke 08.02.2018 (rund 33 Stunden), weitere bis zu 10 Stunden (2017–2021), 2023 einmal 80 Minuten,
  seit 2024 keine. Nach dem Ausfall vom 08.02.2018 (09.–10.02.2018) tragen 241 Kerzen einen Zeitstempel 14,789 s neben dem 5-Minuten-Raster (Original von Binance). Zum Verbinden
  mit anderen Reihen auf das Raster runden: `(t + 150000) // 300000 * 300000`.
- **Funding:** Binance liefert es nur als Monatsdateien. Deshalb endet es am Ende des letzten vollen Monats (30.11.2026), der Dezember folgt
  nach Monatsende. Die Zeitstempel liegen bis zu 47 ms nach 00:00/08:00/16:00 Uhr (UTC).
- **Kennzahlen:** `t` ist die `create_time` der Binance-Datei. Ob sie Beginn oder Ende der 5-Minuten-Periode meint, ist nicht dokumentiert;
  der Wert gilt deshalb erst eine Stunde später als bekannt. Die Reihen enden am letzten Tag mit fertiger Tagesdatei (22.12.2026).
  `tt_cnt` und `tt_sum` sind 2022 zu rund 82 % leer, `taker` 2022 zu rund 29 %, sonst fast vollständig. `oi = 0` an 33 (BTC) bzw. 8 (ETH)
  Stunden sind Fehlwerte der Quelle und wie leer zu behandeln.
- **Kraken 2013–2017:** bei 1.569 Stundenkerzen (fast alle 2013–2016, dünner Handel) liegen Open oder Close knapp außerhalb von High/Low
  (Median 1e-7 relativ, bei 379 Kerzen über 0,1 %, höchstens 3,7 %). Ab 2018 kommt das nicht mehr vor (2017 einmal). Wer diese Jahre
  braucht, setzt `h = max(o,h,c)` und `l = min(o,l,c)`.
- **Kraken-Coins 2026:** bei ADA, DOGE, LINK und XRP liegt in 8–19 % der Kerzen Open oder Close minimal außerhalb von High/Low (höchstens 0,063 %),
  vermutlich weil Open und Close auf die Preisstufe gerundet sind. Bei BTC, ETH, DOT, LTC und SOL kommt das nicht vor.
- **Kraken-Lücke:** vom 01.10. bis 27.11.2026 gibt es keine Aufzeichnung (zwischen `kraken/btceur_5m_2026` und `jarvis_live`).
  Binance deckt diese Zeit ab.
- **Nicht kopiert:** `kraken_btc_eur_5m` in der Datenbank hat 878.614 Zeilen (09/2013 – 09/2026). Ein Vollexport kostet rund 0,9 Mio.
  gelesene Zeilen (Tageslimit 5 Mio.): nur bei Bedarf, in Stücken über mehrere Tage und mit Schlüssel-Seitenwechsel
  (`WHERE timestamp > ? ORDER BY timestamp LIMIT 2000`, nie mit OFFSET). `MIN` und `MAX` nicht in einer Abfrage auf dieser Tabelle
  (das liest alle Zeilen), sondern je `ORDER BY timestamp LIMIT 1` auf- und absteigend.

## Prüfungen beim Anlegen (24.12.2026)

- Alle 27 Dateien: sortiert, eindeutig, keine NaN außer den 4 Live-Zeilen ohne Volumen, Prüfsummen gleich dem Manifest.
- Binance: kein Verstoß gegen High ≥ Open/Close ≥ Low, keine Preise ≤ 0, kein negatives Volumen.
- 5-Minuten-Kerzen zu Tagen zusammengesetzt gegen die Tageskerzen (3.382 vollständige Tage): High, Low und Close zu 100 % gleich,
  Open an 3 Tagen anders (alle 2017), Volumen an 12 Tagen leicht anders (höchstens 2,4 %).
- Zeitgleichlauf: Korrelation der 5-Minuten-Renditen Binance gegen Kraken 5m 2026 = 0,972 und gegen Jarvis-Live = 0,987, jeweils ohne
  Verschiebung am höchsten (bei ±1 Kerze höchstens 0,03). Tagesrenditen Kraken (1h) gegen Binance 1d: 0,983 ohne Verschiebung.
- Preisverhältnis USDT/EUR (Median): 1,16 (Jan.–Sep. 2026), 1,09 (Ende Nov.), 1,07 (Ende Dez.). Es ist kein fester Umrechnungskurs.

## Auswerten, ohne sich zu täuschen

- Bei Kerzen ist `t` der Beginn: Ein Wert gilt erst nach Ende der Kerze als bekannt, Einstieg frühestens zur nächsten Eröffnung.
- **USDT ist nicht EUR.** Die Binance-Reihen ersetzen BTC/EUR bei Kraken nur grob (Richtung und Schwankung ähnlich, Preise und Kosten nicht).
  Ergebnisse brauchen eine Gegenprobe auf den Kraken-Reihen oder den Live-Daten.
- Regel und Zeitraum vor dem Test festlegen und im Optimierungs-Protokoll eintragen. Nie auf demselben Zeitraum anpassen und bewerten.
  Kosten abziehen (Jarvis rechnet 0,25 % Gebühr + 0,1 % Aufschlag je Seite). Eine hohe Trefferquote allein sagt nichts über Gewinn.

## Neu laden

Workflow `.github/workflows/daten-laden.yml` (nur auf diesem Branch) lädt die Binance-Dateien neu (bis gestern) und erneuert das Manifest.
Auslöser: ein Push auf `scanner-test`, der `tools/scanner/daten_laden.py`, `daten_manifest.py` oder die Workflow-Datei ändert (z. B. eine neue
Kommentarzeile in der Workflow-Datei). Von Hand starten geht nicht, solange die Workflow-Datei nicht auf `main` liegt. Programmtest ohne Netz: `python tools/scanner/daten_laden.py --selftest`. Die Jarvis-Live-Datei erneuert sich nicht von selbst;
sie entsteht durch gezielten Export aus `trading_market` (Seiten à 2.000 Zeilen, die Lesekosten entsprechen der Zeilenzahl).
