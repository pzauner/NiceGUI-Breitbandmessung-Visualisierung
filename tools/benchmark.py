"""Read-only benchmark. Run with python -m tools.benchmark --data-path DIR."""
import argparse
import json
import resource
import time
from datetime import datetime, timedelta
from measurements import MeasurementStore
from rendering import export_pdf, render_plot


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data-path', required=True)
    parser.add_argument('--full-pdf', action='store_true')
    args = parser.parse_args()
    store = MeasurementStore(args.data_path)
    for index in range(3):
        start = time.perf_counter()
        snapshot = store.load()
        print(json.dumps({'test': 'loader', 'run': index + 1,
                          'seconds': time.perf_counter() - start,
                          'rows': len(snapshot.measurements), 'skipped': snapshot.skipped_rows}), flush=True)
    for days in (7, 30, None):
        cutoff = None if days is None else datetime.now() - timedelta(days=days)
        rows = [grid for measurement, grid in zip(snapshot.measurements, snapshot.grid_rows)
                if cutoff is None or measurement['datetime'] >= cutoff]
        start = time.perf_counter()
        png = render_plot(rows, (True, True, True), (12, 5))
        print(json.dumps({'test': 'plot', 'days': days, 'rows': len(rows),
                          'seconds': time.perf_counter() - start, 'png_bytes': len(png)}), flush=True)
    for count in (30, 300, 2019, *([len(snapshot.grid_rows)] if args.full_pdf else [])):
        rows = snapshot.grid_rows[-count:]
        if not rows:
            continue
        start = time.perf_counter()
        pdf = export_pdf(rows)
        print(json.dumps({'test': 'pdf', 'rows': len(rows), 'seconds': time.perf_counter() - start,
                          'pdf_bytes': len(pdf),
                          'process_peak_rss_kib': resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}), flush=True)


if __name__ == '__main__':
    main()
