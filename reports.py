"""Pure analysis and report functions, also used by the isolated render worker."""
import io
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from xml.sax.saxutils import escape
import matplotlib
matplotlib.use('Agg')
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, LongTable, TableStyle, Image, PageBreak
from reportlab.lib.units import inch
from reportlab.lib import colors


def _new_figure(figsize):
    fig = Figure(figsize=figsize)
    FigureCanvasAgg(fig)
    return fig, fig.subplots(2, 1)

def filter_measurements_by_timeframe(measurements: List[Dict], days: int) -> List[Dict]:
    """Filtert Messungen nach Zeitfenster (letzte X Tage)."""
    cutoff_date = datetime.now() - timedelta(days=days)
    return [m for m in measurements if m['datetime'] >= cutoff_date]

# ============================================================================
# STATISTIKFUNKTIONEN
# ============================================================================
def calculate_statistics(measurements: List[Dict]) -> Dict[str, Any]:
    """Berechnet Statistiken für eine Liste von Messungen."""
    if not measurements:
        return {
            'count': 0, 'avg_download': 0, 'avg_upload': 0, 'avg_ping': 0,
            'min_download': 0, 'max_download': 0, 'min_upload': 0, 'max_upload': 0,
            'min_ping': 0, 'max_ping': 0
        }

    downloads = [m['download'] for m in measurements]
    uploads = [m['upload'] for m in measurements]
    pings = [m['ping'] for m in measurements]

    return {
        'count': len(measurements),
        'avg_download': sum(downloads) / len(downloads),
        'avg_upload': sum(uploads) / len(uploads),
        'avg_ping': sum(pings) / len(pings),
        'min_download': min(downloads),
        'max_download': max(downloads),
        'min_upload': min(uploads),
        'max_upload': max(uploads),
        'min_ping': min(pings),
        'max_ping': max(pings),
    }

def export_to_markdown(rows: List[Dict]) -> str:
    """Erstellt Markdown-Tabelle aus Messungen."""
    if not rows:
        return "# Breitbandmessung Export\n\nKeine Daten verfügbar."

    markdown = "# Breitbandmessung - Messdaten Export\n\n"
    markdown += f"**Exportiert am**: {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}\n"
    markdown += f"**Anzahl Messungen**: {len(rows)}\n\n"

    markdown += "## Statistiken\n\n"
    downloads = [float(r['Download (Mbit/s)']) for r in rows]
    uploads = [float(r['Upload (Mbit/s)']) for r in rows]
    pings = [float(r['Ping (ms)']) for r in rows]

    markdown += f"| Metrik | Wert |\n"
    markdown += f"|--------|------|\n"
    markdown += f"| Ø Download | {sum(downloads)/len(downloads):.2f} Mbit/s |\n"
    markdown += f"| Min Download | {min(downloads):.2f} Mbit/s |\n"
    markdown += f"| Max Download | {max(downloads):.2f} Mbit/s |\n"
    markdown += f"| Ø Upload | {sum(uploads)/len(uploads):.2f} Mbit/s |\n"
    markdown += f"| Min Upload | {min(uploads):.2f} Mbit/s |\n"
    markdown += f"| Max Upload | {max(uploads):.2f} Mbit/s |\n"
    markdown += f"| Ø Ping | {sum(pings)/len(pings):.2f} ms |\n"
    markdown += f"| Min Ping | {min(pings):.2f} ms |\n"
    markdown += f"| Max Ping | {max(pings):.2f} ms |\n\n"

    markdown += "## Messdaten\n\n"
    markdown += "| Datum/Uhrzeit | Download | Upload | Ping | OS | Browser |\n"
    markdown += "|---|---|---|---|---|---|\n"
    for row in rows:
        markdown += f"| {row['Datum/Uhrzeit']} | {row['Download (Mbit/s)']} | {row['Upload (Mbit/s)']} | {row['Ping (ms)']} | {row['Betriebssystem']} | {row['Internet-Browser']} |\n"

    return markdown

def generate_chart(rows: List[Dict]) -> bytes:
    """Erstellt ein Diagramm mit Download, Upload und Ping mit Datum/Uhrzeit auf X-Achse."""
    if not rows:
        return b''

    # Daten extrahieren
    datetimes = [datetime.fromisoformat(r['Datum/Uhrzeit']) if isinstance(r['Datum/Uhrzeit'], str) and 'T' in r['Datum/Uhrzeit']
                 else r['Datum/Uhrzeit'] for r in rows]
    downloads = [float(r['Download (Mbit/s)']) for r in rows]
    uploads = [float(r['Upload (Mbit/s)']) for r in rows]
    pings = [float(r['Ping (ms)']) for r in rows]

    # Plot erstellen
    fig, (ax1, ax2) = _new_figure((12, 6))

    x_pos = range(len(datetimes))

    # Download/Upload Plot
    ax1.plot(x_pos, downloads, 'b-o', label='Download', linewidth=2, markersize=4)
    ax1.plot(x_pos, uploads, 'g-s', label='Upload', linewidth=2, markersize=4)
    ax1.set_ylabel('Mbit/s', fontsize=10)
    ax1.set_title('Download & Upload', fontsize=12, fontweight='bold')
    ax1.legend()
    ax1.grid(True, alpha=0.3)

    # Ping Plot
    ax2.plot(x_pos, pings, 'r-^', label='Ping', linewidth=2, markersize=4)
    ax2.set_ylabel('ms', fontsize=10)
    ax2.set_xlabel('Zeit', fontsize=10)
    ax2.set_title('Laufzeit (Ping)', fontsize=12, fontweight='bold')
    ax2.legend()
    ax2.grid(True, alpha=0.3)

    # X-Achsen Labels mit Datum/Uhrzeit
    # Zeige alle 5. Label um Überlappung zu vermeiden
    label_interval = max(1, len(datetimes) // 10)
    x_labels = [dt.strftime('%d.%m\n%H:%M') if i % label_interval == 0 else ''
                for i, dt in enumerate(datetimes)]

    ax1.set_xticks(x_pos[::label_interval])
    ax1.set_xticklabels(x_labels[::label_interval], fontsize=8)
    ax2.set_xticks(x_pos[::label_interval])
    ax2.set_xticklabels(x_labels[::label_interval], fontsize=8)

    # Tight layout für bessere Spacing
    fig.tight_layout()

    # In BytesIO speichern
    img_buffer = io.BytesIO()
    fig.savefig(img_buffer, format='png', dpi=100, bbox_inches='tight')
    img_buffer.seek(0)
    fig.clear()

    return img_buffer.getvalue()

def markdown_to_pdf(markdown_content: str, rows: List[Dict], filename: str = "messdaten_export.pdf") -> bytes:
    """Konvertiert Markdown zu PDF mit Tabellen und Chart."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=0.5*inch, bottomMargin=0.5*inch)
    styles_dict = get_pdf_styles()

    story = []

    # Titel
    story.append(Paragraph("Breitbandmessung - Messdaten Export", styles_dict['title']))
    story.append(Spacer(1, 0.1*inch))

    # Meta Info
    meta_text = f"<b>Exportiert am:</b> {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}<br/><b>Anzahl Messungen:</b> {len(rows)}"
    story.append(Paragraph(meta_text, styles_dict['normal']))
    story.append(Spacer(1, 0.2*inch))

    # Statistik Tabelle
    story.append(Paragraph("Statistiken", styles_dict['heading']))
    downloads = [float(r['Download (Mbit/s)']) for r in rows]
    uploads = [float(r['Upload (Mbit/s)']) for r in rows]
    pings = [float(r['Ping (ms)']) for r in rows]

    stats_data = [
        ['Metrik', 'Wert'],
        ['Ø Download', f"{sum(downloads)/len(downloads):.2f} Mbit/s"],
        ['Min Download', f"{min(downloads):.2f} Mbit/s"],
        ['Max Download', f"{max(downloads):.2f} Mbit/s"],
        ['Ø Upload', f"{sum(uploads)/len(uploads):.2f} Mbit/s"],
        ['Min Upload', f"{min(uploads):.2f} Mbit/s"],
        ['Max Upload', f"{max(uploads):.2f} Mbit/s"],
        ['Ø Ping', f"{sum(pings)/len(pings):.2f} ms"],
        ['Min Ping', f"{min(pings):.2f} ms"],
        ['Max Ping', f"{max(pings):.2f} ms"],
    ]

    stats_table = Table(stats_data, colWidths=[3*inch, 2*inch])
    stats_table.setStyle(get_header_table_style())
    story.append(stats_table)
    story.append(Spacer(1, 0.2*inch))

    # Chart
    story.append(Paragraph("Visualisierung", styles_dict['heading']))
    chart_img_bytes = generate_chart(rows)
    if chart_img_bytes:
        chart_buffer = io.BytesIO(chart_img_bytes)
        chart_img = Image(chart_buffer, width=6*inch, height=3.6*inch)
        story.append(chart_img)
        story.append(Spacer(1, 0.2*inch))

    # Messdaten Tabelle
    story.append(PageBreak())
    story.append(Paragraph("Messdaten", styles_dict['heading']))

    # Messdaten kompakt formatieren
    header = ['Datum/Uhrzeit', 'Download', 'Upload', 'Ping', 'OS', 'Browser']
    body = []
    for row in rows:
        # Datum lesbar
        dt_disp = row['Datum/Uhrzeit']
        try:
            dt_disp = datetime.fromisoformat(row['Datum/Uhrzeit']).strftime('%d.%m.%Y %H:%M:%S')
        except Exception:
            pass
        body.append([
            dt_disp,
            f"{float(row['Download (Mbit/s)']):.2f}",
            f"{float(row['Upload (Mbit/s)']):.2f}",
            f"{float(row['Ping (ms)']):.0f}",
            Paragraph(escape(str(row['Betriebssystem'])), styles_dict['small']),
            Paragraph(escape(str(row['Internet-Browser'])), styles_dict['small']),
        ])

    story.extend(_measurement_tables(header, body))

    # PDF-Metadaten setzen
    def _set_info(canvas, _doc):
        canvas.setTitle('Breitbandmessung - Messdaten Export')
        canvas.setAuthor('https://github.com/pzauner/NiceGUI-Breitbandmessung-Visualisierung')
        canvas.setSubject('Messdaten-Export')

    doc.build(story, onFirstPage=_set_info, onLaterPages=_set_info)
    buffer.seek(0)
    return buffer.getvalue()

def generate_bnetza_pdf(result: Dict, contract_download: float, contract_upload: float, selected_rows: List[Dict]) -> bytes:
    """Erstellt einen professionellen BNetzA-Prüfbericht als PDF."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=0.5*inch, bottomMargin=0.5*inch)
    styles_dict = get_pdf_styles()

    story = []

    # Titel
    story.append(Paragraph("Prüfzusammenfassung gemäß BNetzA-Anforderungen (informativ)", styles_dict['title']))
    story.append(Paragraph(f"<b>Generiert:</b> {datetime.now().strftime('%d.%m.%Y %H:%M:%S')}", styles_dict['normal']))
    story.append(Spacer(1, 0.05*inch))
    story.append(Paragraph(
        "Diese Auswertung ist eine Orientierung anhand Ihrer Messreihen (Breitbandmessung Desktop-App).\n"
        "Der rechtssichere Nachweis erfolgt ausschließlich über das Messprotokoll der Bundesnetzagentur.",
        styles_dict['normal'])
    )
    story.append(Spacer(1, 0.2*inch))

    # Vertragsparameter
    story.append(Paragraph("Vertragsparameter", styles_dict['heading']))
    contract_data = [
        ['Parameter', 'Wert'],
        ['Download-Geschwindigkeit', f'{contract_download:.0f} Mbit/s'],
        ['Upload-Geschwindigkeit', f'{contract_upload:.0f} Mbit/s'],
    ]
    contract_table = Table(contract_data, colWidths=[3*inch, 2*inch])
    contract_table.setStyle(get_header_table_style())
    story.append(contract_table)
    story.append(Spacer(1, 0.2*inch))

    # Anforderungen Status
    story.append(Paragraph("Kriterien gemäß BNetzA-Anforderungen (informativ)", styles_dict['heading']))
    if result['valid']:
        story.append(Paragraph("✅ Kriterien erfüllt", styles_dict['status_pass']))
    else:
        story.append(Paragraph("❌ Kriterien nicht erfüllt", styles_dict['status_fail']))
        story.append(Spacer(1, 0.1*inch))
        story.append(Paragraph("<b>Hinweise:</b>", styles_dict['normal']))
        for error in result['errors']:
            story.append(Paragraph(f"• {error}", styles_dict['normal']))

    story.append(Spacer(1, 0.2*inch))

    # Minderleistung (informativ)
    story.append(Paragraph("Hinweise auf Minderleistung (informativ)", styles_dict['heading']))
    if result['valid']:
        if result['minderleistung']:
            story.append(Paragraph("⚠️ Hinweis: Kriterien deuten auf Minderleistung hin", styles_dict['status_warning']))
            story.append(Paragraph(result['minderleistung_reason'], styles_dict['normal']))
        else:
            story.append(Paragraph("✓ Kein Hinweis auf Minderleistung", styles_dict['status_pass']))
    else:
        story.append(Paragraph("Bewertung nicht möglich – Mindestkriterien (30 Messungen, 3 Tage, Abstände) nicht erfüllt", styles_dict['normal']))

    story.append(Spacer(1, 0.2*inch))

    # Statistiken
    story.append(Paragraph("Messdaten-Statistiken", styles_dict['heading']))
    stats = result['stats']
    stats_data = [
        ['Metrik', 'Wert'],
        ['Gesamte Messungen', str(stats['total_measurements'])],
        ['Messtage', str(stats['dates'])],
        ['Zeitraum', stats['date_range']],
        ['Ø Download', f"{stats['avg_download']:.2f} Mbit/s"],
        ['Min Download', f"{stats['min_download']:.2f} Mbit/s"],
        ['Max Download', f"{stats['max_download']:.2f} Mbit/s"],
        ['Ø Upload', f"{stats['avg_upload']:.2f} Mbit/s"],
        ['Min Upload', f"{stats['min_upload']:.2f} Mbit/s"],
        ['Max Upload', f"{stats['max_upload']:.2f} Mbit/s"],
        ['90% erreicht (DL/UL)', f"{stats.get('reached_90_pct_days_dl', 0)}/3 / {stats.get('reached_90_pct_days_ul', 0)}/3"],
        ['Minimalgeschwindigkeit unterschritten (DL/UL)', f"{stats.get('below_min_days_dl', 0)}/3 / {stats.get('below_min_days_ul', 0)}/3"],
        ['Normalgeschwindigkeit ≥ Vertrag (DL/UL)', f"{stats.get('percentage_normal_dl', 0.0):.1f}% / {stats.get('percentage_normal_ul', 0.0):.1f}%"],
    ]
    # Werte-Spalte etwas breiter machen
    stats_table = Table(stats_data, colWidths=[3.0*inch, 2.0*inch])
    stats_table.setStyle(get_header_table_style())
    story.append(stats_table)

    # Vereinfachte Minderung nach §57 Abs. 4 TKG (Satz 2)
    # Annahme: vertraglich maximal/normal/minimal = contract_* (vereinfachter Fall)
    try:
        avg_dl = float(stats.get('avg_download', 0.0))
        avg_ul = float(stats.get('avg_upload', 0.0))
        c_dl = float(stats.get('contract_download', contract_download))
        c_ul = float(stats.get('contract_upload', contract_upload))
        ratio_dl = min(avg_dl / c_dl, 1.0) if c_dl > 0 else 1.0
        ratio_ul = min(avg_ul / c_ul, 1.0) if c_ul > 0 else 1.0
        minderung_dl = max(0.0, (1.0 - ratio_dl) * 100.0)
        minderung_ul = max(0.0, (1.0 - ratio_ul) * 100.0)
        empfohlene_minderung = max(minderung_dl, minderung_ul)
        story.append(Spacer(1, 0.2*inch))
        story.append(Paragraph("Vereinfachte Minderungsberechnung (§57 Abs. 4 TKG)", styles_dict['heading']))
        mind_table = Table([
            ['Größe', 'Vertrag (Mbit/s)', 'Ø gemessen (Mbit/s)', 'Minderung %'],
            ['Download', f"{c_dl:.0f}", f"{avg_dl:.2f}", f"{minderung_dl:.1f}%"],
            ['Upload', f"{c_ul:.0f}", f"{avg_ul:.2f}", f"{minderung_ul:.1f}%"],
            ['Empfehlung', '-', '-', f"{empfohlene_minderung:.1f}%"],
        ], colWidths=[1.4*inch, 1.3*inch, 1.6*inch, 1.2*inch])
        mind_table.setStyle(get_header_table_style())
        story.append(mind_table)
        story.append(Paragraph("Hinweis: Vereinfachte Berechnung. Maßgeblich sind die Vorgaben der BNetzA und Ihr individueller Vertrag.", styles_dict['normal']))
    except Exception:
        pass

    # Warnungen
    if result['warnings']:
        story.append(Spacer(1, 0.2*inch))
        story.append(Paragraph("Warnungen", styles_dict['heading']))
        for warning in result['warnings']:
            story.append(Paragraph(f"⚠ {warning}", styles_dict['normal']))

    # Verweise
    story.append(Spacer(1, 0.2*inch))
    story.append(Paragraph("Weiterführende Informationen", styles_dict['heading']))
    story.append(Paragraph('Bundesnetzagentur: Internetgeschwindigkeit – Nachweisverfahren: <a href="https://www.bundesnetzagentur.de/DE/Vportal/TK/InternetTelefon/Internetgeschwindigkeit/start.html">Link</a>', styles_dict['normal']))
    story.append(Paragraph('Allgemeinverfügung (Az.: 120-3945-1/2021): <a href="https://www.bundesnetzagentur.de/DE/Fachthemen/Telekommunikation/Breitband/Breitbandgeschwindigkeiten/Allgemeinverfuegung_neu.pdf?__blob=publicationFile&v=1">PDF</a>', styles_dict['normal']))
    story.append(Paragraph('Handreichung zum Nachweisverfahren: <a href="https://www.bundesnetzagentur.de/DE/Fachthemen/Telekommunikation/Breitband/Breitbandgeschwindigkeiten/Handreichung_neu.pdf?__blob=publicationFile&v=1">PDF</a>', styles_dict['normal']))

    # Messdaten Tabelle
    story.append(PageBreak())
    story.append(Paragraph("Gemessene Daten", styles_dict['heading']))

    # Messdaten kompakt formatieren wie im normalen Export
    header = ['Datum/Uhrzeit', 'Download', 'Upload', 'Ping', 'OS', 'Browser']
    body = []
    for row in selected_rows:
        dt_disp = row['Datum/Uhrzeit']
        try:
            dt_disp = datetime.fromisoformat(row['Datum/Uhrzeit']).strftime('%d.%m.%Y %H:%M:%S')
        except Exception:
            pass
        body.append([
            dt_disp,
            f"{float(row['Download (Mbit/s)']):.2f}",
            f"{float(row['Upload (Mbit/s)']):.2f}",
            f"{float(row['Ping (ms)']):.0f}",
            Paragraph(escape(str(row['Betriebssystem'])), styles_dict['small']),
            Paragraph(escape(str(row['Internet-Browser'])), styles_dict['small']),
        ])
    story.extend(_measurement_tables(header, body))

    # PDF-Metadaten setzen
    def _set_info(canvas, _doc):
        canvas.setTitle('Prüfzusammenfassung gemäß BNetzA-Anforderungen (informativ)')
        canvas.setAuthor('https://github.com/pzauner/NiceGUI-Breitbandmessung-Visualisierung')
        canvas.setSubject('Informative Prüfzusammenfassung gemäß BNetzA-Kriterien auf Basis Ihrer Messreihen')

    doc.build(story, onFirstPage=_set_info, onLaterPages=_set_info)
    buffer.seek(0)
    return buffer.getvalue()

# ============================================================================
# PDF HELPER FUNCTIONS
# ============================================================================
def _measurement_tables(header, body):
    # Bound ReportLab's repeated page-splitting work for large full-data exports.
    # Every row is retained, and each continued page repeats the column headings.
    widths = [1.8*inch, 0.9*inch, 0.9*inch, 0.6*inch, 1.0*inch, 2.4*inch]
    for start in range(0, len(body), 250):
        table = LongTable([header] + body[start:start + 250], repeatRows=1, colWidths=widths)
        table.setStyle(get_header_table_style())
        yield table


def get_pdf_styles():
    """Gibt alle benötigten PDF-Styles zurück."""
    styles = getSampleStyleSheet()

    return {
        'title': ParagraphStyle(
            'CustomTitle',
            parent=styles['Heading1'],
            fontSize=16,
            textColor=colors.HexColor('#1f4788'),
            spaceAfter=12,
            fontName='Helvetica-Bold'
        ),
        'heading': ParagraphStyle(
            'CustomHeading',
            parent=styles['Heading2'],
            fontSize=12,
            textColor=colors.HexColor('#2c5aa0'),
            spaceAfter=8,
            fontName='Helvetica-Bold'
        ),
        'normal': styles['Normal'],
        'status_pass': ParagraphStyle(
            'StatusPass',
            parent=styles['Normal'],
            fontSize=12,
            textColor=colors.HexColor('#16a34a'),
            fontName='Helvetica-Bold',
            spaceAfter=8
        ),
        'status_fail': ParagraphStyle(
            'StatusFail',
            parent=styles['Normal'],
            fontSize=12,
            textColor=colors.HexColor('#dc2626'),
            fontName='Helvetica-Bold',
            spaceAfter=8
        ),
        'status_warning': ParagraphStyle(
            'StatusWarning',
            parent=styles['Normal'],
            fontSize=12,
            textColor=colors.HexColor('#ea580c'),
            fontName='Helvetica-Bold',
            spaceAfter=8
        ),
        'small': ParagraphStyle(
            'Small',
            parent=styles['Normal'],
            fontSize=9,
            leading=11,
        ),
    }

def get_header_table_style():
    """Header-Tabellen-Style."""
    return TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#2c5aa0')),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, 0), 11),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.grey),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f0f0f0')]),
    ])

# ============================================================================
# BNETZA CHECKER
# ============================================================================
def check_bnetza_requirements(measurements: List[Dict], contract_download: float, contract_upload: float) -> Dict[str, Any]:
    """
    Prüft BNetzA-Anforderungen für Minderleistung bei Festnetz-Internetzugängen.
    Eine Minderleistung liegt vor, wenn MINDESTENS EINE dieser Bedingungen erfüllt ist:
    1. Nicht an mindestens 2 von 3 Messtagen jeweils mindestens einmal 90% der vertraglich
       vereinbarten maximalen Geschwindigkeit erreicht
    2. Die normalerweise zur Verfügung stehende Geschwindigkeit nicht in 90% der Messungen erreicht
    3. An mindestens 2 von 3 Messtagen jeweils mindestens einmal die minimale Geschwindigkeit unterschritten
    Zusätzliche Anforderungen (müssen alle erfüllt sein):
    4. 30 Messungen an 3 unterschiedlichen Kalendertagen (10 pro Tag)
    5. Max. 14 Kalendertage Gesamtdauer, min. 1 Tag Abstand zwischen Messtagen
    6. Zwischen 5. und 6. Messung: min. 3 Stunden; zwischen anderen: min. 5 Minuten
    """

    from collections import defaultdict

    result = {
        'valid': False,
        'errors': [],
        'warnings': [],
        'stats': {},
        'minderleistung': False,
        'minderleistung_details': {},
        'minderleistung_reason': '',
    }

    if not measurements or len(measurements) < 30:
        result['errors'].append(f'Es werden mindestens 30 Messungen benötigt, gefunden: {len(measurements)}')
        return result


    # ========== ANFORDERUNG 4: Gruppiere nach Datum ==========
    by_date = defaultdict(list)
    dates = set()

    for m in measurements:
        date = m['datetime'].date()
        dates.add(date)
        by_date[date].append(m)

    sorted_dates = sorted(dates)

    # Prüfe auf genau 3 Tage
    if len(sorted_dates) != 3:
        result['errors'].append(f'Es werden genau 3 unterschiedliche Tage benötigt, gefunden: {len(sorted_dates)}')
        # Initialisiere stats bei Fehler
        all_downloads = [m['download'] for m in measurements]
        all_uploads = [m['upload'] for m in measurements]
        result['stats'] = {
            'total_measurements': len(measurements),
            'dates': len(sorted_dates),
            'date_range': f'{sorted_dates[0]} bis {sorted_dates[-1]}' if sorted_dates else 'N/A',
            'avg_download': sum(all_downloads) / len(all_downloads) if all_downloads else 0,
            'min_download': min(all_downloads) if all_downloads else 0,
            'max_download': max(all_downloads) if all_downloads else 0,
            'avg_upload': sum(all_uploads) / len(all_uploads) if all_uploads else 0,
            'min_upload': min(all_uploads) if all_uploads else 0,
            'max_upload': max(all_uploads) if all_uploads else 0,
            'contract_download': 0, 'contract_upload': 0,
            'reached_90_pct_days_dl': 0, 'reached_90_pct_days_ul': 0,
            'below_min_days_dl': 0, 'below_min_days_ul': 0,
            'percentage_normal_dl': 0, 'percentage_normal_ul': 0,
        }
        return result

    # 10 Messungen pro Tag?
    for date in sorted_dates:
        count = len(by_date[date])
        if count != 10:
            result['errors'].append(f'Tag {date}: {count} Messungen gefunden (benötigt: 10)')

    if result['errors']:
        return result

    # ========== ANFORDERUNG 5: Max. 14 Tage Gesamtdauer? ==========
    duration_days = (sorted_dates[-1] - sorted_dates[0]).days
    if duration_days > 14:
        result['errors'].append(f'Messungen über {duration_days} Tage verteilt (max. 14 Tage)')
        return result

    # Min. 1 Tag Abstand zwischen Messtagen?
    for i in range(len(sorted_dates) - 1):
        gap_days = (sorted_dates[i+1] - sorted_dates[i]).days
        if gap_days < 2:  # 2 Tage Differenz = 1 Tag Abstand
            result['errors'].append(f'Abstand Tag {sorted_dates[i]} zu {sorted_dates[i+1]}: {gap_days-1} Tag(e) (benötigt: min. 1)')

    if result['errors']:
        return result

    # ========== ANFORDERUNG 6: Abstände zwischen Messungen pro Tag ==========
    for date in sorted_dates:
        day_measurements = sorted(by_date[date], key=lambda m: m['datetime'])
        for i in range(len(day_measurements) - 1):
            time_diff = day_measurements[i+1]['datetime'] - day_measurements[i]['datetime']
            time_diff_minutes = time_diff.total_seconds() / 60

            if i == 4:  # Zwischen 5. und 6. Messung
                if time_diff_minutes < 180:  # 3 Stunden
                    result['warnings'].append(
                        f'Tag {date}: Abstand zw. 5. und 6. Messung: {time_diff_minutes:.0f} Min (benötigt: 180 Min)'
                    )
            else:
                if time_diff_minutes < 5:
                    result['warnings'].append(
                        f'Tag {date}: Abstand zw. Messung {i+1} und {i+2}: {time_diff_minutes:.1f} Min (benötigt: 5 Min)'
                    )

    # Wenn bis hier ok, ist die Basisanforderung erfüllt
    result['valid'] = True

    # ========== MINDERLEISTUNG PRÜFEN ==========

    # Normalerweise verfügbare Geschwindigkeit = Vertragsgeschwindigkeit
    normal_speed_dl = contract_download
    normal_speed_ul = contract_upload

    # 90% der Vertragsgeschwindigkeit
    threshold_90_pct_dl = contract_download * 0.9
    threshold_90_pct_ul = contract_upload * 0.9

    # Minimale Geschwindigkeit = 30% der Vertragsgeschwindigkeit (BNetzA-Standard)
    min_speed_dl = contract_download * 0.3
    min_speed_ul = contract_upload * 0.3


    # ========== BEDINGUNG 1: 90% an mindestens 2 von 3 Tagen erreicht? ==========
    days_reached_90_pct_dl = 0
    days_reached_90_pct_ul = 0

    for date in sorted_dates:
        day_measurements = by_date[date]
        if any(m['download'] >= threshold_90_pct_dl for m in day_measurements):
            days_reached_90_pct_dl += 1
        if any(m['upload'] >= threshold_90_pct_ul for m in day_measurements):
            days_reached_90_pct_ul += 1

    condition1_dl_failed = days_reached_90_pct_dl < 2
    condition1_ul_failed = days_reached_90_pct_ul < 2
    condition1_failed = condition1_dl_failed or condition1_ul_failed

    result['minderleistung_details']['condition1'] = {
        'check': 'Mindestens 2 von 3 Tagen mit 90% Vertragsgeschwindigkeit',
        'download': {'reached_days': days_reached_90_pct_dl, 'failed': condition1_dl_failed},
        'upload': {'reached_days': days_reached_90_pct_ul, 'failed': condition1_ul_failed},
        'failed': condition1_failed
    }

    # ========== BEDINGUNG 2: 90% der Messungen mit Normalgeschwindigkeit ==========
    measurements_reaching_normal_dl = sum(1 for m in measurements if m['download'] >= normal_speed_dl)
    measurements_reaching_normal_ul = sum(1 for m in measurements if m['upload'] >= normal_speed_ul)

    pct_normal_dl = (measurements_reaching_normal_dl / len(measurements)) * 100
    pct_normal_ul = (measurements_reaching_normal_ul / len(measurements)) * 100

    condition2_dl_failed = pct_normal_dl < 90
    condition2_ul_failed = pct_normal_ul < 90
    condition2_failed = condition2_dl_failed or condition2_ul_failed

    result['minderleistung_details']['condition2'] = {
        'check': '90% aller Messungen mit Normalgeschwindigkeit',
        'download': {'percentage': pct_normal_dl, 'failed': condition2_dl_failed},
        'upload': {'percentage': pct_normal_ul, 'failed': condition2_ul_failed},
        'failed': condition2_failed
    }

    # ========== BEDINGUNG 3: Minimale Geschwindigkeit unterschritten an 2+ Tagen ==========
    days_below_min_dl = 0
    days_below_min_ul = 0

    for date in sorted_dates:
        day_measurements = by_date[date]
        if any(m['download'] < min_speed_dl for m in day_measurements):
            days_below_min_dl += 1
        if any(m['upload'] < min_speed_ul for m in day_measurements):
            days_below_min_ul += 1

    condition3_dl_failed = days_below_min_dl >= 2
    condition3_ul_failed = days_below_min_ul >= 2
    condition3_failed = condition3_dl_failed or condition3_ul_failed

    result['minderleistung_details']['condition3'] = {
        'check': 'Minimale Geschwindigkeit unterschritten an 2+ Tagen',
        'download': {'failed_days': days_below_min_dl, 'failed': condition3_dl_failed},
        'upload': {'failed_days': days_below_min_ul, 'failed': condition3_ul_failed},
        'failed': condition3_failed
    }

    # Minderleistung wenn MINDESTENS EINE Bedingung erfüllt
    if condition1_failed or condition2_failed or condition3_failed:
        result['minderleistung'] = True
        reasons = []

        if condition1_dl_failed:
            reasons.append(f'Download: Nur {days_reached_90_pct_dl}/3 Tagen 90% erreicht')
        if condition1_ul_failed:
            reasons.append(f'Upload: Nur {days_reached_90_pct_ul}/3 Tagen 90% erreicht')
        if condition2_dl_failed:
            reasons.append(f'Download: {pct_normal_dl:.1f}% Messungen mit Normalgeschwindigkeit (benötigt 90%)')
        if condition2_ul_failed:
            reasons.append(f'Upload: {pct_normal_ul:.1f}% Messungen mit Normalgeschwindigkeit (benötigt 90%)')
        if condition3_dl_failed:
            reasons.append(f'Download: Minimale Geschwindigkeit an {days_below_min_dl} Tagen unterschritten')
        if condition3_ul_failed:
            reasons.append(f'Upload: Minimale Geschwindigkeit an {days_below_min_ul} Tagen unterschritten')

        result['minderleistung_reason'] = ' | '.join(reasons)
    else:
        result['minderleistung_reason'] = 'Keine Minderleistung erkannt - alle Anforderungen erfüllt'

    # Statistiken
    all_downloads = [m['download'] for m in measurements]
    all_uploads = [m['upload'] for m in measurements]

    result['stats'] = {
        'total_measurements': len(measurements),
        'dates': len(sorted_dates),
        'date_range': f'{sorted_dates[0]} bis {sorted_dates[-1]}',
        'avg_download': sum(all_downloads) / len(all_downloads),
        'min_download': min(all_downloads),
        'max_download': max(all_downloads),
        'avg_upload': sum(all_uploads) / len(all_uploads),
        'min_upload': min(all_uploads),
        'max_upload': max(all_uploads),
        'contract_download': contract_download,
        'contract_upload': contract_upload,
        'reached_90_pct_days_dl': days_reached_90_pct_dl,
        'reached_90_pct_days_ul': days_reached_90_pct_ul,
        'below_min_days_dl': days_below_min_dl,
        'below_min_days_ul': days_below_min_ul,
        'percentage_normal_dl': pct_normal_dl,
        'percentage_normal_ul': pct_normal_ul,
    }

    return result

# Helper: Wähle verbraucherfreundliches 30er-Subset (3 Tage x 10 Messungen)

def select_bnetza_subset(measurements: List[Dict]) -> List[Dict] | None:
    """Wählt ein gültiges Subset von genau 30 Messungen (3 Tage x 10),
    das die BNetzA-Anforderungen (Punkte 4-6) erfüllt. Liefert None, wenn keins gefunden.
    """
    if not measurements or len(measurements) < 30:
        return None
    # Gruppieren nach Datum
    by_date: Dict[datetime.date, List[Dict]] = {}
    for m in measurements:
        by_date.setdefault(m['datetime'].date(), []).append(m)
    # Compute each day's original greedy choice once. Restrict triples to the
    # same 14-day window while preserving the original oldest-first ordering.
    candidates = {}
    for day, rows in sorted(by_date.items()):
        if len(rows) < 10:
            continue
        chosen = []
        for row in sorted(rows, key=lambda item: item['datetime']):
            if not chosen or (row['datetime'] - chosen[-1]['datetime']).total_seconds() >= (10800 if len(chosen) == 5 else 300):
                chosen.append(row)
            if len(chosen) == 10:
                break
        if len(chosen) == 10:
            candidates[day] = chosen
    dates = list(candidates)
    for i, first in enumerate(dates):
        for j in range(i + 1, len(dates)):
            second = dates[j]
            if (second - first).days > 14:
                break
            if (second - first).days < 2:
                continue
            for k in range(j + 1, len(dates)):
                third = dates[k]
                if (third - first).days > 14:
                    break
                if (third - second).days >= 2:
                    return candidates[first] + candidates[second] + candidates[third]
    return None
