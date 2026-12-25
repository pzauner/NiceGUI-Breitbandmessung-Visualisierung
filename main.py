"""NiceGUI dashboard with shared data snapshots and isolated report rendering."""
import argparse
import asyncio
import base64
import logging
from datetime import datetime, timedelta
from pathlib import Path

import yaml
from nicegui import app, run, ui

from measurements import MeasurementStore, chronological_rows
from rendering import export_bnetza, export_csv, export_pdf, in_worker, render_plot, shutdown_worker
from reports import calculate_statistics

parser = argparse.ArgumentParser(add_help=False)
parser.add_argument('--data-path', default=None)
parser.add_argument('--port', type=int, default=None)
args, _ = parser.parse_known_args()
with Path(__file__).with_name('config.yaml').open(encoding='utf-8') as stream:
    config = yaml.safe_load(stream)
store = MeasurementStore(args.data_path or config['data']['measurements_path'])
app.on_shutdown(shutdown_worker)
logger = logging.getLogger(__name__)

METRICS = [
    ('Anzahl Messungen', 'count'), ('Ø Download (Mbit/s)', 'avg_download'),
    ('Min Download', 'min_download'), ('Max Download', 'max_download'),
    ('Ø Upload (Mbit/s)', 'avg_upload'), ('Min Upload', 'min_upload'),
    ('Max Upload', 'max_upload'), ('Ø Ping (ms)', 'avg_ping'),
    ('Min Ping', 'min_ping'), ('Max Ping', 'max_ping'),
]


@ui.page('/')
def index():
    snapshot = None
    filtered_rows = []
    selected_ids = []
    revision = 0
    data_revision = 0
    plot_bytes = b''
    render_lock = asyncio.Lock()
    reload_lock = asyncio.Lock()
    export_lock = asyncio.Lock()
    total_stats = calculate_statistics([])

    with ui.header(elevated=True).classes('w-full'):
        ui.label(config['ui']['title']).classes('text-2xl font-bold')
    with ui.row().classes('w-full gap-4 p-4'):
        with ui.column().classes('flex-1 min-w-80'):
            with ui.card().classes('w-full'):
                ui.label('Filter').classes('text-lg font-bold')
                timeframe = ui.select({'all': 'Alle Daten', '1': 'Letzte 24 Stunden',
                                       '7': 'Letzte 7 Tage', '30': 'Letzte 30 Tage'},
                                      value='7', label='Zeitraum').classes('w-full')
                loading_label = ui.label('Messungen werden geladen …').classes('text-sm')
            with ui.card().classes('w-full'):
                ui.label('Messdaten').classes('text-lg font-bold')
                grid = ui.aggrid({
                    'columnDefs': [
                        {'headerName': 'Datum/Uhrzeit', 'field': 'datetime', 'filter': 'agTextColumnFilter', 'sort': 'desc',
                         ':valueFormatter': 'p => p.value ? new Date(p.value).toLocaleString("de-DE") : ""'},
                        *[{'headerName': label, 'field': field, 'filter': 'agNumberColumnFilter', 'sortable': True,
                           ':valueFormatter': f'p => p.value == null ? "" : p.value.toFixed({digits})'}
                          for label, field, digits in [('Download (Mbit/s)', 'download', 2),
                                                       ('Upload (Mbit/s)', 'upload', 2), ('Ping (ms)', 'ping', 0)]],
                        {'headerName': 'Betriebssystem', 'field': 'os', 'filter': 'agTextColumnFilter'},
                        {'headerName': 'Browser', 'field': 'browser', 'filter': 'agTextColumnFilter'},
                    ],
                    'rowData': [], ':getRowId': 'params => params.data.id',
                    'rowSelection': {'mode': 'multiRow'}, 'pagination': True,
                    'paginationPageSize': 20, 'domLayout': 'normal',
                }).classes('w-full h-[65vh]')
                with ui.row().classes('gap-2 pt-2'):
                    pdf_button = ui.button('Als PDF exportieren', icon='file_download')
                    csv_button = ui.button('Als CSV exportieren', icon='table_chart')
                    reload_button = ui.button('Daten neuladen', icon='refresh')
                    check_button = ui.button('Minderleistungsprüfung', icon='check_circle')
        with ui.column().classes('flex-1 min-w-80'):
            with ui.card().classes('w-full'):
                ui.label('Statistiken').classes('text-lg font-bold')
                stats_table = ui.table(columns=[
                    {'name': 'metric', 'label': 'Metrik', 'field': 'metric', 'align': 'left'},
                    {'name': 'gesamt', 'label': 'Gesamt', 'field': 'gesamt', 'align': 'right'},
                    {'name': 'auswahl', 'label': 'Auswahl', 'field': 'auswahl', 'align': 'right'},
                ], rows=[], row_key='metric').classes('w-full max-h-96')
            with ui.card().classes('w-full'):
                ui.label('Zeitserie: Download, Upload & Ping').classes('text-lg font-bold')
                with ui.row().classes('gap-2 pb-3'):
                    chips = [ui.chip(label, icon=icon, color=color, selectable=True, selected=True)
                             for label, icon, color in [('Download', 'cloud_download', 'blue'),
                                                        ('Upload', 'cloud_upload', 'orange'),
                                                        ('Ping', 'speed', 'green')]]
                image_button = ui.button('Schaubild herunterladen', icon='image')
                plot = ui.image().classes('w-full')
                empty_label = ui.label('Keine Messungen im gewählten Zeitraum.').classes('text-sm')
                empty_label.set_visibility(False)

    # One dialog per client; controls and selection are isolated between tabs.
    with ui.dialog() as dialog, ui.card().classes('w-96'):
        ui.label('Minderleistungsprüfung').classes('text-lg font-bold')
        ui.label('Prüft die Messdaten im gewählten Zeitraum.').classes('text-sm')
        contract_dl = ui.number('Download (Mbit/s)', value=300, min=1).classes('w-full')
        contract_ul = ui.number('Upload (Mbit/s)', value=150, min=1).classes('w-full')
        check_timeframe = ui.select({'all': 'Alle Messungen', '30': 'Letzte 30 Tage', '90': 'Letzte 90 Tage'},
                                    value='30', label='Zeitraum').classes('w-full')
        with ui.row().classes('gap-2 pt-4'):
            run_check_button = ui.button('Prüfen', icon='check_circle')
            ui.button('Abbrechen', on_click=dialog.close)

    def chosen_rows():
        if snapshot is None:
            return []
        return chronological_rows(snapshot.by_id, selected_ids)

    def display_rows():
        return chosen_rows() if selected_ids else filtered_rows

    def update_stats():
        values = display_rows()
        stats = calculate_statistics(values)
        stats_table.rows = [
            {'metric': label,
             'gesamt': total_stats[field] if field == 'count' else f'{total_stats[field]:.2f}',
             'auswahl': stats[field] if field == 'count' else f'{stats[field]:.2f}'}
            for label, field in METRICS
        ]
        stats_table.update()

    async def update_plot():
        nonlocal revision, plot_bytes
        revision += 1
        requested = revision
        image_button.disable()
        rows = display_rows()
        if not rows:
            plot_bytes = b''
            plot.set_visibility(False)
            empty_label.set_text('Keine Messungen im gewählten Zeitraum.')
            empty_label.set_visibility(True)
            return
        visible = tuple(chip.selected for chip in chips)
        # At most one render per page is in flight; queued obsolete requests do no work.
        async with render_lock:
            if requested != revision:
                return
            try:
                rendered = await in_worker(render_plot, rows, visible, tuple(config['plot']['figsize']))
            except Exception:
                logger.exception('Diagramm konnte nicht erstellt werden')
                if requested == revision:
                    plot_bytes = b''
                    plot.set_visibility(False)
                    empty_label.set_text('Diagramm konnte nicht erstellt werden. Bitte erneut versuchen.')
                    empty_label.set_visibility(True)
                    ui.notify('Diagramm konnte nicht erstellt werden.', type='negative')
                return
            if requested != revision:
                return
            plot_bytes = rendered
            plot.set_source('data:image/png;base64,' + base64.b64encode(rendered).decode('ascii'))
            plot.set_visibility(True)
            empty_label.set_visibility(False)
            image_button.enable()

    async def apply_timeframe():
        nonlocal filtered_rows, selected_ids, data_revision
        data_revision += 1
        selected_ids = []
        if snapshot is None:
            return
        cutoff = None if timeframe.value == 'all' else datetime.now() - timedelta(days=int(timeframe.value))
        filtered_rows = [grid_row for row, grid_row in zip(snapshot.measurements, snapshot.grid_rows)
                         if cutoff is None or row['datetime'] >= cutoff]
        # Ignore selection events from the previous data set, including delayed/throttled events.
        grid.options['context'] = {'revision': data_revision}
        grid.options['rowData'] = filtered_rows
        grid.update()
        update_stats()
        await update_plot()

    async def reload_data():
        nonlocal snapshot, total_stats
        async with reload_lock:
            reload_button.disable()
            loading_label.set_text('Messungen werden geladen …')
            try:
                loaded = await run.io_bound(store.load)
                snapshot = loaded
                total_stats = calculate_statistics(snapshot.measurements)
                detail = f'{len(snapshot.measurements):,} Messungen geladen'.replace(',', '.')
                if snapshot.skipped_rows or snapshot.unreadable_files:
                    detail += f'; {snapshot.skipped_rows} ungültige Zeilen, {snapshot.unreadable_files} nicht lesbare Dateien'
                loading_label.set_text(detail)
                await apply_timeframe()
            except Exception:
                logger.exception('Messdaten konnten nicht geladen werden')
                loading_label.set_text('Messdaten konnten nicht geladen werden.')
                ui.notify('Fehler beim Laden der Messdaten.', type='negative')
            finally:
                reload_button.enable()

    async def selection_changed(event):
        nonlocal selected_ids
        payload = event.args
        if not isinstance(payload, dict) or payload.get('revision') != data_revision:
            return
        allowed = {row['id'] for row in filtered_rows}
        selected_ids = [str(key) for key in payload.get('ids', []) if str(key) in allowed]
        update_stats()
        await update_plot()

    async def download_selection(kind):
        nonlocal selected_ids
        # Query the live selection for export, independently of throttled plot events.
        requested_data = data_revision
        selection = await ui.run_javascript(
            f'const grid = getElement({grid.id}); '
            'return {revision: grid.gridOptions.context?.revision, '
            'ids: grid.api.getSelectedNodes().map(node => node.id)};', timeout=10)
        if requested_data != data_revision or selection.get('revision') != data_revision:
            ui.notify('Der Zeitraum wurde geändert. Bitte die Auswahl erneut exportieren.')
            return
        allowed = {row['id'] for row in filtered_rows}
        selected_ids = [str(key) for key in selection.get('ids', []) if str(key) in allowed]
        rows = chosen_rows()
        if not rows:
            ui.notify('Keine Zeilen ausgewählt')
            return
        if export_lock.locked():
            ui.notify('Ein Export wird bereits erstellt.')
            return
        async with export_lock:
            notice = ui.notification(f'{kind.upper()} wird generiert …', type='ongoing', spinner=True, timeout=None)
            try:
                content = await in_worker(export_pdf if kind == 'pdf' else export_csv, rows)
                ui.download(content, f'messdaten_export_{datetime.now():%Y%m%d_%H%M%S}.{kind}')
                ui.notify(f'{kind.upper()} exportiert', type='positive')
            except Exception:
                logger.exception('Export fehlgeschlagen')
                ui.notify('Export fehlgeschlagen.', type='negative')
            finally:
                notice.dismiss()

    async def run_check():
        if snapshot is None:
            return
        days = check_timeframe.value
        cutoff = None if days == 'all' else datetime.now() - timedelta(days=int(days))
        measurements = [row for row in snapshot.measurements if cutoff is None or row['datetime'] >= cutoff]
        if len(measurements) < 30:
            ui.notify(f'Zu wenig Messungen im gewählten Zeitraum: {len(measurements)}/30', type='negative')
            return
        if not contract_dl.value or not contract_ul.value or contract_dl.value <= 0 or contract_ul.value <= 0:
            ui.notify('Bitte positive Vertragsgeschwindigkeiten eingeben.', type='negative')
            return
        if export_lock.locked():
            ui.notify('Ein Export wird bereits erstellt.')
            return
        async with export_lock:
            run_check_button.disable()
            notice = ui.notification('Messreihe wird geprüft und PDF erstellt …', type='ongoing', spinner=True, timeout=None)
            try:
                content, valid = await in_worker(export_bnetza, measurements, float(contract_dl.value), float(contract_ul.value))
                ui.download(content, f'bnetza_bericht_{datetime.now():%Y%m%d_%H%M%S}.pdf')
                dialog.close()
                ui.notify('Prüfbericht exportiert' if valid else 'Prüfbericht exportiert: Mindestanforderungen nicht erfüllt',
                          type='positive' if valid else 'warning')
            except Exception:
                logger.exception('Prüfbericht konnte nicht erstellt werden')
                ui.notify('Prüfbericht konnte nicht erstellt werden.', type='negative')
            finally:
                notice.dismiss()
                run_check_button.enable()

    def download_image():
        if plot_bytes:
            ui.download(plot_bytes, f'plot_{datetime.now():%Y%m%d_%H%M%S}.png')

    grid.on('selectionChanged', selection_changed,
            js_handler=f'event => emit({{revision: event.context?.revision, ids: getElement({grid.id}).api.getSelectedNodes().map(node => node.id)}})',
            throttle=0.15, leading_events=False, trailing_events=True)
    timeframe.on_value_change(apply_timeframe)
    for chip in chips:
        chip.on_selection_change(update_plot)
    pdf_button.on_click(lambda: download_selection('pdf'))
    csv_button.on_click(lambda: download_selection('csv'))
    reload_button.on_click(reload_data)
    check_button.on_click(dialog.open)
    run_check_button.on_click(run_check)
    image_button.on_click(download_image)
    image_button.disable()
    ui.timer(0, reload_data, once=True)


if __name__ == '__main__':
    ui.run(host=config['ui']['host'], port=args.port or config['ui']['port'],
           title=config['ui']['title'], reload=False)
