"""Bounded process worker: Matplotlib never shares a process with the UI loop."""
import asyncio
import io
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

_executors = {}


async def in_worker(function, *args):
    # Separate single-process queues keep full-data PDFs from delaying live plots.
    channel = 'plot' if function is render_plot else 'export'
    if channel not in _executors:
        _executors[channel] = ProcessPoolExecutor(
            max_workers=1, mp_context=multiprocessing.get_context('spawn'))
    executor = _executors[channel]
    try:
        return await asyncio.get_running_loop().run_in_executor(executor, function, *args)
    except BrokenProcessPool:
        if _executors.get(channel) is executor:
            del _executors[channel]
        executor.shutdown(wait=False, cancel_futures=True)
        raise


def shutdown_worker():
    for executor in _executors.values():
        executor.shutdown(wait=False, cancel_futures=True)
    _executors.clear()


def render_plot(rows, visible, figsize):
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from datetime import datetime

    figure = Figure(figsize=figsize)
    FigureCanvasAgg(figure)
    ax = figure.subplots()
    ax.set_xlabel('Zeitpunkt', fontsize=10, fontweight='bold')
    ax.set_ylabel('Geschwindigkeit (Mbit/s)', fontsize=10, fontweight='bold')
    ax.grid(True, alpha=0.3)
    lines = []
    x = range(len(rows))
    marker_size = 4 if len(rows) <= 300 else 0
    for field, enabled, color, marker, label in (
        ('download', visible[0], 'blue', 'o', 'Download (Mbit/s)'),
        ('upload', visible[1], 'orange', 's', 'Upload (Mbit/s)'),
    ):
        if enabled:
            line, = ax.plot(x, [r[field] for r in rows], color=color, marker=marker,
                            markersize=marker_size, linewidth=2, label=label)
            lines.append(line)
    if visible[2]:
        ping_ax = ax.twinx()
        ping_ax.set_ylabel('Ping (ms)', fontsize=10, fontweight='bold', color='green')
        line, = ping_ax.plot(x, [r['ping'] for r in rows], color='green', marker='^',
                             markersize=marker_size, linewidth=2, label='Ping (ms)')
        lines.append(line)
    if lines:
        figure.legend(lines, [line.get_label() for line in lines], loc='upper left', fontsize=9)
    ticks = list(range(0, len(rows), max(1, len(rows) // 10)))
    ax.set_xticks(ticks)
    ax.set_xticklabels([datetime.fromisoformat(rows[i]['datetime']).strftime('%d.%m\n%H:%M')
                       for i in ticks], fontsize=8)
    figure.tight_layout()
    buffer = io.BytesIO()
    figure.savefig(buffer, format='png', dpi=150)
    figure.clear()
    return buffer.getvalue()


def export_csv(rows):
    import csv
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['Datum/Uhrzeit', 'Download (Mbit/s)', 'Upload (Mbit/s)', 'Ping (ms)', 'Betriebssystem', 'Browser'])
    writer.writerows((r['datetime'], r['download'], r['upload'], r['ping'], r['os'], r['browser']) for r in rows)
    return output.getvalue().encode('utf-8')


def report_rows(rows):
    return [{'Datum/Uhrzeit': r['datetime'], 'Download (Mbit/s)': r['download'],
             'Upload (Mbit/s)': r['upload'], 'Ping (ms)': r['ping'],
             'Betriebssystem': r['os'], 'Internet-Browser': r['browser']} for r in rows]


def export_pdf(rows):
    from reports import markdown_to_pdf
    return markdown_to_pdf('', report_rows(rows))


def export_bnetza(measurements, contract_download, contract_upload):
    from collections import defaultdict
    from reports import select_bnetza_subset, check_bnetza_requirements, generate_bnetza_pdf
    subset = select_bnetza_subset(measurements)
    if subset:
        result = check_bnetza_requirements(subset, contract_download, contract_upload)
        used = subset
    else:
        by_date = defaultdict(list)
        for row in measurements:
            by_date[row['datetime'].date()].append(row)
        dates = sorted(by_date)
        top = sorted(by_date, key=lambda date: len(by_date[date]), reverse=True)[:3]
        result = {
            'valid': False,
            'errors': ['Es konnten keine 30 Messungen auf 3 Kalendertage (je 10) innerhalb von 14 Tagen mit geforderten Abständen gebildet werden.',
                       'Top-Tage (Anzahl Messungen): ' + ', '.join(f'{date}: {len(by_date[date])}' for date in top)],
            'warnings': [], 'minderleistung': False, 'minderleistung_details': {},
            'minderleistung_reason': 'Prüfung nicht möglich: Mindestanforderungen an Messplan nicht erfüllt',
            'stats': {
                'total_measurements': len(measurements), 'dates': len(dates),
                'date_range': f'{dates[0]} bis {dates[-1]}' if dates else 'N/A',
                'contract_download': contract_download, 'contract_upload': contract_upload,
                **{f'{operation}_{field}': function([r[field] for r in measurements])
                   for field in ('download', 'upload')
                   for operation, function in (('avg', lambda values: sum(values) / len(values) if values else 0),
                                                ('min', lambda values: min(values, default=0)),
                                                ('max', lambda values: max(values, default=0)))},
            },
        }
        used = measurements
    rows = report_rows([{**r, 'datetime': r['datetime'].isoformat()} for r in used])
    return generate_bnetza_pdf(result, contract_download, contract_upload, rows), result['valid']
