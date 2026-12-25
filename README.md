# Breitbandmessung Visualisierung

Eine moderne Web-Anwendung zur Visualisierung und Analyse von automatisiert aggregierten [Breitbandmessungsdaten](https://github.com/fabianbees/breitbandmessung-docker) mit NiceGUI.

## Überblick

![Overview](images/overview.png)

Weitere Screenshots & Features:

- Minderleistungsprüfungsbericht (PDF-Export): zeigt eine informative Prüfzusammenfassung gemäß BNetzA‑Anforderungen auf Basis Ihrer Messreihen, inkl. Links zur Allgemeinverfügung/Handreichung sowie einfacher Minderungsabschätzung.  
  ![Minderleistungsprüfungsbericht – PDF](images/Minderleistungspruefungsbericht-PDF-Export.png)
- Minderleistungsprüfung – Messreihe: Nimmt auch die Messpunkte der Beurteilung mit auf.  
  ![Minderleistungsprüfung – Messreihe](images/Minderleistungspruefung-Messreihe.png)
- Ausgewählte Werte (PDF-Export): Export der vom Nutzer selektierten Zeilen aus dem Grid. Mit Schaubild, Statistik und gelistet in sauberem Tabellenlayout mit lesbarer Datum/Zeit‑Formatierung.  
  ![Ausgewählte Werte – PDF](images/selected-values-PDF-Export.png)

## Installation (lokal)

```bash
# Abhängigkeiten installieren
uv sync --frozen

# Anwendung starten (lokal)
uv run main.py
```

## Verwendung

Die Anwendung ist unter `http://localhost:9191` erreichbar (konfigurierbar via `config.yaml`).

### Konfiguration

Die Datei `config.yaml` enthält zentrale Einstellungen:

```yaml
data:
  # Pfad zu den Messprotokollen (z. B. gemountetes Verzeichnis im Container)
  measurements_path: "/storage/data/messprotokolle"

ui:
  title: "Breitbandmessung Visualisierung"
  port: 9191
  host: "0.0.0.0"

plot:
  figsize: [12, 5]
```

### CSV-Format

Messdateien müssen dem Pattern `Breitbandmessung_DD_MM_YYYY_HH_MM_SS.csv` entsprechen und folgendes Format haben:

```csv
"Messzeitpunkt";"Download (Mbit/s)";"Upload (Mbit/s)";"Laufzeit (ms)";"Test-ID";"Version";"Betriebssystem";"Internet-Browser";"Uhrzeit"
"13.05.2025";"94,73";"90,59";"8";"test-id";"4.49";"Linux";"Chrome";"01:00:46"
```

## Features

- 📊 Line Plots für Download, Upload und Ping
- 🔍 AGGrid mit Filtern und Multi-Select
- 📈 Statistiken (Gesamt & Auswahl)
- 💾 Export (PDF mit Markdown-Formatierung oder CSV)
- 🔄 Neuladen von CSV-Dateien
- 🎨 Responsive UI
- 🛡️ BNetzA-Check inkl. PDF-Export

## Deployment mit Docker Compose

### 1) Dockerfile

```dockerfile
FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y \
    build-essential \
    libfreetype6-dev \
    libpng-dev \
    libjpeg-dev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml uv.lock /app/

RUN pip install --no-cache-dir uv && \
    uv sync --frozen --no-dev --no-install-project

COPY README.md /app/
COPY main.py measurements.py reports.py rendering.py /app/
COPY config.yaml /app/

ENV PATH="/app/.venv/bin:$PATH"

EXPOSE 9191

CMD ["python", "main.py"]


```

Hinweis: Falls du zusätzliche Dateien/Ordner (z. B. `sample/`) nutzt, ergänze entsprechende COPY-Zeilen.

### 2) docker-compose.yml

```yaml
version: "3.9"
services:
  app:
    build: .
    container_name: breitband-nicegui-app
    restart: unless-stopped
    ports:
      - "9191:9191"  # host:container, muss mit config.yaml ui.port übereinstimmen
    environment:
      - PYTHONUNBUFFERED=1
      - MPLBACKEND=Agg
    volumes:
      - ./config.yaml:/app/config.yaml:ro
      - /storage/data/messprotokolle:/storage/data/messprotokolle:ro  # Pfad mit Mess-CSV (anpassen)
```

### 3) Start

```bash
docker compose build
docker compose up -d
```

Danach ist die App unter `http://localhost:9191` erreichbar.

### 4) Quickstart

Variante A (empfohlen): Repository klonen und starten

```bash
git clone https://github.com/pzauner/NiceGUI-Breitbandmessung-Visualisierung.git
cd NiceGUI-Breitbandmessung-Visualisierung
# Optional: config.yaml anpassen
docker compose up -d --build
```

Quell-Repository dieser App: [`pzauner/NiceGUI-Breitbandmessung-Visualisierung`](https://github.com/pzauner/NiceGUI-Breitbandmessung-Visualisierung)

### CSV-Quelle / Messdaten

Diese Visualisierung arbeitet mit CSV-Dateien aus diesem Projekt: [`fabianbees/breitbandmessung-docker`](https://github.com/fabianbees/breitbandmessung-docker).

- Stelle sicher, dass die erzeugten CSVs im Host-Dateisystem liegen und per Volume in den Container gemountet werden (Standard in dieser App: `/storage/data/messprotokolle`).
- Dateinamensmuster laut Vorgabe: `Breitbandmessung_DD_MM_YYYY_HH_MM_SS.csv`.

Beispiel (Volume-Mount in `docker-compose.yml` dieser App) inkl. Flag zum Überschreiben des CSV-Pfads:

```yaml
services:
  app:
    volumes:
      - ./config.yaml:/app/config.yaml:ro
      - /pfad/zu/deinen/csvs:/storage/data/messprotokolle:ro
    command: ["python", "main.py", "--data-path", "/storage/data/messprotokolle"]
```

## Projekt mit uv & pyproject.toml

Das Projekt nutzt:
- **uv**: Moderner Python Package Manager
- **pyproject.toml**: Projekt-Konfiguration (PEP 621)

```bash
# Neue Abhängigkeit hinzufügen
uv add <paketname>

# Direkt starten
uv run main.py --data-path /pfad/zu/csvs
```

Dokumentation: https://docs.astral.sh/uv/

## Hinweise zu URLs

Die verfügbaren URLs der NiceGUI-App sind zur Laufzeit über `from nicegui import app` per `app.urls` abrufbar. Beispiel:

```python
from nicegui import app, ui

@ui.page('/')
def index():
    for url in app.urls:
        ui.link(url, target=url)

ui.run(host='0.0.0.0', port=9191, title='Breitbandmessung Visualisierung')
```

## Performance und Prüfungen

Die Anwendung hält einen gemeinsamen Datenbestand und getrennte Filter/Auswahlen pro Browser-Tab.
Beim Neuladen werden nur neue oder geänderte CSV-Dateien erneut geparst; gelöschte Dateien entfallen.
Ungültige Zeilen und nicht lesbare Dateien werden in der Oberfläche gezählt.

Diagramme und Exporte entstehen in zwei getrennten Prozessen mit jeweils einem Worker.
Dadurch verzögert auch ein großer PDF-Export keine Diagrammaktualisierungen.
Das Diagramm verwendet PNG und behält alle Messpunkte; bei größeren Reihen entfallen nur die einzelnen Punktsymbole.
Statistiken, Tabellen und Exporte verwenden immer die vollständigen gewählten Daten.
Schnelle Auswahlwechsel verwerfen veraltete Render-Ergebnisse.

Die Bibliotheksversionen für Docker werden aus `uv.lock` installiert; der Produktionsserver startet ohne Auto-Reload.

```bash
uv sync --frozen --extra dev
uv run --frozen python -m pytest -q
uv run --frozen python -m compileall -q main.py measurements.py reports.py rendering.py
```

Für die PDF-Inhaltsprüfung wird `pdftotext` aus Poppler benötigt (unter Debian/Fedora: `poppler-utils`).
Messwerte und Grenzen der Performance-Prüfung stehen in [docs/performance.md](docs/performance.md).

Die optionale Browserprüfung läuft gegen eine gestartete Instanz und benötigt Chromium:

```bash
BREITBAND_TEST_URL=http://localhost:9191 uv run --with playwright python -m tools.browser_smoke
```

Ein vorhandenes Chromium kann über `BROWSER_EXECUTABLE=/absoluter/pfad/zu/chromium` gewählt werden.
