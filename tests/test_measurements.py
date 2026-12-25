import csv
from concurrent.futures import ThreadPoolExecutor

from measurements import MeasurementStore


def write_measurement(directory, suffix='one', download='94,73'):
    path = directory / f'Breitbandmessung_{suffix}.csv'
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream, delimiter=';')
        writer.writerow(['Messzeitpunkt', 'Download (Mbit/s)', 'Upload (Mbit/s)', 'Laufzeit (ms)',
                         'Test-ID', 'Version', 'Betriebssystem', 'Internet-Browser', 'Uhrzeit'])
        writer.writerow(['25.12.2026', download, '90,59', '8', 'test', '4.49', 'Linux', 'Chrome', '01:00:46'])
    return path


def test_reload_reuses_unchanged_files_and_reflects_changes_and_deletions(tmp_path, monkeypatch):
    first_file = write_measurement(tmp_path)
    store = MeasurementStore(tmp_path)
    reads = []
    original = store._read
    monkeypatch.setattr(store, '_read', lambda path: (reads.append(path), original(path))[1])
    first = store.load()
    assert first.measurements[0]['download'] == 94.73
    assert store.load() is first
    assert len(reads) == 1
    second_file = write_measurement(tmp_path, 'two', '10,00')
    second = store.load()
    assert len(reads) == 2
    assert first.grid_rows[0]['id'] == second.grid_rows[0]['id']
    write_measurement(tmp_path, download='20,00')
    third = store.load()
    assert len(reads) == 3
    assert sorted(row['download'] for row in third.measurements) == [10, 20]
    assert first.measurements[0]['download'] == 94.73
    first_file.unlink()
    second_file.unlink()
    empty = store.load()
    assert empty.measurements == ()
    assert empty.grid_rows == ()
    assert store.load() is empty


def test_invalid_rows_are_counted_without_turning_missing_values_into_zero(tmp_path):
    write_measurement(tmp_path, download='')
    snapshot = MeasurementStore(tmp_path).load()
    assert not snapshot.measurements
    assert snapshot.skipped_rows == 1
    assert snapshot.unreadable_files == 0


def test_unreadable_file_is_retried(tmp_path, monkeypatch):
    write_measurement(tmp_path)
    store = MeasurementStore(tmp_path)
    original = store._read
    monkeypatch.setattr(store, '_read', lambda path: ((), 0, 1))
    assert store.load().unreadable_files == 1
    monkeypatch.setattr(store, '_read', original)
    assert len(store.load().measurements) == 1


def test_concurrent_loads_share_a_complete_snapshot(tmp_path):
    write_measurement(tmp_path)
    store = MeasurementStore(tmp_path)
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(lambda _: store.load(), range(8)))
    assert all(snapshot is results[0] for snapshot in results)
    assert len(results[0].by_id) == 1


def test_missing_directory_is_empty(tmp_path):
    assert MeasurementStore(tmp_path / 'missing').load().measurements == ()


def test_file_changed_during_read_keeps_previous_complete_rows(tmp_path, monkeypatch):
    write_measurement(tmp_path)
    store = MeasurementStore(tmp_path)
    first = store.load()
    write_measurement(tmp_path, download='20,00')
    original = store._read
    def read_while_writer_updates(path):
        loaded = original(path)
        write_measurement(tmp_path, download='30,00')
        return loaded
    monkeypatch.setattr(store, '_read', read_while_writer_updates)
    unstable = store.load()
    assert unstable.measurements == first.measurements
    assert unstable.unreadable_files == 1
    monkeypatch.setattr(store, '_read', original)
    stable = store.load()
    assert stable.measurements[0]['download'] == 30
    assert stable.unreadable_files == 0


def test_disappearing_entry_does_not_skip_the_rest_of_the_directory(tmp_path, monkeypatch):
    import contextlib
    import measurements
    write_measurement(tmp_path)
    original = measurements.os.scandir
    class MissingEntry:
        name = 'Breitbandmessung_vanished.csv'
        def is_file(self):
            return True
        def stat(self):
            raise FileNotFoundError
    @contextlib.contextmanager
    def scandir(path):
        with original(path) as iterator:
            yield iter([MissingEntry(), *iterator])
    monkeypatch.setattr(measurements.os, 'scandir', scandir)
    snapshot = MeasurementStore(tmp_path).load()
    assert len(snapshot.measurements) == 1


def test_truncated_numeric_field_is_counted(tmp_path):
    (tmp_path / 'Breitbandmessung_truncated.csv').write_text(
        'Messzeitpunkt;Uhrzeit;Download (Mbit/s);Upload (Mbit/s);Laufzeit (ms)\n'
        '25.12.2026;01:00:00;100;20\n', encoding='utf-8')
    snapshot = MeasurementStore(tmp_path).load()
    assert not snapshot.measurements
    assert snapshot.skipped_rows == 1


def test_selection_is_chronological_regardless_of_click_order():
    from measurements import chronological_rows
    by_id = {'early': {'datetime': '2026-01-01T10:00:00'},
             'late': {'datetime': '2026-01-01T12:00:00'}}
    assert chronological_rows(by_id, ['late', 'early']) == [by_id['early'], by_id['late']]
