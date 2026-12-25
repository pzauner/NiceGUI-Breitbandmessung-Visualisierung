"""Incremental CSV loading with atomic, shared snapshots."""
import csv
import itertools
import os
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class Snapshot:
    measurements: tuple
    grid_rows: tuple
    by_id: dict
    skipped_rows: int
    unreadable_files: int


class MeasurementStore:
    def __init__(self, path):
        self.path = Path(path)
        self._files = {}
        self._ids = itertools.count()
        self._lock = threading.Lock()
        self._snapshot = None

    def load(self):
        # Serialise reloads; published snapshots and their rows are never mutated.
        with self._lock:
            entries = {}
            try:
                with os.scandir(self.path) as directory:
                    for entry in directory:
                        if not (entry.name.startswith('Breitbandmessung_') and entry.name.endswith('.csv')):
                            continue
                        try:
                            if entry.is_file():
                                stat = entry.stat()
                                entries[entry.name] = (stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size, stat.st_ino)
                        except FileNotFoundError:
                            continue
            except FileNotFoundError:
                pass
            updated = {}
            for name in sorted(entries):
                signature = entries[name]
                cached = self._files.get(name)
                if cached is not None and cached[0] == signature:
                    updated[name] = cached
                    continue
                measurements, skipped, unreadable = self._read(self.path / name)
                # A writer can replace/extend a file while we read. Retry it next reload.
                try:
                    stat = (self.path / name).stat()
                    after = (stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size, stat.st_ino)
                except FileNotFoundError:
                    after = None
                if after != signature:
                    measurements = cached[1] if cached is not None else ()
                    skipped = cached[2] if cached is not None else 0
                    unreadable = 1
                updated[name] = (signature if after == signature and not unreadable else None,
                                 measurements, skipped, unreadable)
            if self._snapshot is not None and entries.keys() == self._files.keys() and all(
                updated[name] is self._files[name] for name in entries
            ):
                return self._snapshot
            measurements = tuple(sorted(
                (row for _, rows, _, _ in updated.values() for row in rows),
                key=lambda row: row['datetime'],
            ))
            grid_rows = tuple({
                'id': row['id'], 'datetime': row['datetime'].isoformat(),
                **{field: row[field] for field in ('download', 'upload', 'ping', 'os', 'browser')},
            } for row in measurements)
            snapshot = Snapshot(measurements, grid_rows, {row['id']: row for row in grid_rows},
                                sum(value[2] for value in updated.values()),
                                sum(value[3] for value in updated.values()))
            self._files, self._snapshot = updated, snapshot
            return snapshot

    def _read(self, path):
        measurements, skipped = [], 0
        try:
            with path.open(encoding='utf-8', newline='') as stream:
                for row in csv.DictReader(stream, delimiter=';'):
                    try:
                        date = row.get('Messzeitpunkt', '').strip('"')
                        time = row.get('Uhrzeit', '').strip('"')
                        measurements.append({
                            'id': str(next(self._ids)),
                            'datetime': datetime.strptime(f'{date} {time}', '%d.%m.%Y %H:%M:%S'),
                            'date': date, 'time': time,
                            'download': float(row.get('Download (Mbit/s)', '0').replace(',', '.')),
                            'upload': float(row.get('Upload (Mbit/s)', '0').replace(',', '.')),
                            'ping': float(row.get('Laufzeit (ms)', '0')),
                            'test_id': row.get('Test-ID', '').strip('"'),
                            'version': row.get('Version', '').strip('"'),
                            'os': row.get('Betriebssystem', '').strip('"'),
                            'browser': row.get('Internet-Browser', '').strip('"'),
                        })
                    except (ValueError, TypeError, AttributeError):
                        skipped += 1
        except (OSError, UnicodeError, csv.Error):
            return (), skipped, 1
        return tuple(measurements), skipped, 0


def chronological_rows(by_id, ids):
    """Keep the chosen time series chronological regardless of checkbox click order."""
    return sorted((by_id[key] for key in ids if key in by_id), key=lambda row: row['datetime'])
