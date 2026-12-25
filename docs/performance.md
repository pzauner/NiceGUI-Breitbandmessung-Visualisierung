# Performance-Prüfung vom 25. Dezember 2026

Datensatz: 40.258 CSV-Dateien, zusammen 11.748.636 Bytes; 40.251 valide Messungen über 609 Tage.
Sieben Zeilen enthalten leere numerische Felder und werden wie bisher übersprungen; die Oberfläche zählt sie jetzt ausdrücklich.
Der Import wurde vorab gegen das Quellenmanifest geprüft. Es wurden keine Messdaten ins Repository übernommen.

## Umgebung und Methode

Baseline: `cddb40d2b48e6381b9e63e14584315386b3c1fe0`, unveränderte Funktionen per AST extrahiert.
Gemini 4 Neon hat UI- und ReportLab-Baselines unabhängig gemessen.
Messrechner: desktop, Python 3.12.0, NiceGUI 3.0.4, Matplotlib 3.10.7, ReportLab 4.4.4.
Auf dem NAS laufen dieselben Bibliotheksversionen mit Python 3.12.12.
Wall-Clock-Zeiten ohne Profiler; separate Speicherprofile. Caches waren warm, insbesondere der Font-Cache.
Die dynamischen Zeitfenster können während der Untersuchung um eine Messung variieren.
Einzelmessungen dienen der Engpassanalyse und sind keine Laufzeitgarantie für andere Rechner.

## Beobachtungen und Änderungen

- Originaler UI-Plot im Gesamtbestand: 1,32 s auf dem UI-Thread, 15,95 MB SVG bzw. 17,09 MB JSON,
  rund 121.000 SVG-Markierungen. PNG mit allen Punkten und ohne Punktsymbole bei größeren Reihen:
  rund 0,32 s, 125–131 KB bei 150 DPI. Keine Verdichtung oder Kürzung der Messwerte.
- Originaler PDF-Export mit 2.019 Zeilen: 7,60 s. Jeder Datenpunkt bekam zwei Achsenmarkierungen,
  obwohl fast alle unbeschriftet waren. Der Fix erzeugt nur die tatsächlich beschrifteten Markierungen.
- ReportLab war der zweite Engpass: Die Vollbestandstabelle mit rund 40.000 Zeilen überschritt
  selbst nach dem Achsen-Fix 35 s. Auch eine einzelne LongTable blieb überlinear (40-s-Timeout).
  Begrenzte Tabellenblöcke mit wiederholten Überschriften erhalten sämtliche Zeilen.
  Der vollständige PDF-Export wurde damit in 15,61 s fertig (rund 3,13 MB PDF, Prozess-Peak 382 MiB).
- Diagramm- und Exportaufgaben haben getrennte Single-Prozess-Queues. Ein langer PDF-Export
  blockiert weder den UI-Thread noch die Diagramm-Queue. Pro Tab wird höchstens ein Export gestartet.
- Der Dateicache prüft Name, Größe, Änderungs-/Statuszeit und Inode. Ein warmer Reload braucht lokal
  rund 0,17 s. Kaltes Laden baut zusätzlich Cache, IDs und UI-Snapshot auf und ist daher nicht schneller
  als der alte Loader. Änderungen und Löschungen werden übernommen; instabile Dateien werden erneut gelesen.
- Die bisherige Reihenfolge und die Greedy-Auswahl der 30er-Messreihe bleiben erhalten.
  Tagesauswahlen werden einmal berechnet und Tripel auf das vorhandene 14-Tage-Fenster begrenzt.
- Die Tabelle überträgt weiterhin den vollständigen gefilterten Bestand an AGGrid.
  Pagination begrenzt die dargestellten Zeilen. Die Rückrichtung überträgt nur IDs statt kompletter Zeilen.
  Schnelle Auswahlwechsel tragen eine Datenrevision; veraltete Render-Ergebnisse werden verworfen.

## Nachweise

Der neue Loader liefert für alle 40.251 validen Messungen dieselben fachlichen Werte wie der alte Loader.
Regressionstests prüfen Cache-Hits, Änderungen, Löschungen, instabile/unlesbare Dateien,
konkurrierendes Laden, chronologische Auswahl, Worker-Neustart nach einem Prozessabsturz, die bisherige Messreihenauswahl, erhaltene Diagrammpunkte und Extrema,
PDF-Text über Tabellengrenzen, CSV-Inhalte und die Event-Loop-Reaktionsfähigkeit während eines Exports.

Ein Vollbestand-PDF-Download wurde im Browser in 17,58 s abgeschlossen. Die Textprüfung zählte
alle 40.251 Messzeilen. Währenddessen dauerte eine Diagrammänderung 0,48 s; parallele HTTP-Requests
antworteten innerhalb von 18 ms. Separate Prozesse für Plot und Export verhindern die gegenseitige Blockade.

16 Regressionstests bestehen. Der gebaute Container wurde mit Chromium geprüft, einschließlich
eines Exports unmittelbar nach dem Auswahlklick und des Übergangs auf einen leeren Zeitraum.

Ein echter Chromium-Lauf prüfte Einzel-/Gesamtauswahl, Abwählen, Zeitfilter,
CSV mit allen 40.251 Zeilen, PDF, Minderleistungsbericht und getrennte Zustände zweier Tabs ohne JavaScript-Fehler.

```bash
uv sync --frozen --extra dev
uv run --frozen python -m pytest -q
uv run --frozen python -m tools.benchmark --data-path /pfad/zu/messprotokollen --full-pdf
```

Der Benchmark liest die Daten ausschließlich und gibt nur Anzahlen, Zeiten, Größen und Speicherwerte aus.
Vollständige PDF-Exporte können weiterhin länger dauern als Diagrammaktualisierungen.
Der verbleibende große UI-Datentransfer ist AGGrid (rund 5,74 MB vor zusätzlichen IDs im Gesamtbestand).
Serverseitige Pagination würde Filter-/Auswahlsemantik ändern und wurde deshalb nicht eingeführt.
