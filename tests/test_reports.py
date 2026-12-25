import ast
import asyncio
import io
import random
import subprocess
import time
from datetime import datetime, timedelta
from itertools import combinations
from typing import List, Dict

from PIL import Image

from reports import select_bnetza_subset, calculate_statistics
from rendering import export_pdf, export_csv, render_plot, in_worker, shutdown_worker


def rows(count):
    return [{'id': str(i), 'datetime': (datetime(2026, 12, 1) + timedelta(minutes=i)).isoformat(),
             'download': 0.01 if i == count // 2 else 100 + i / 100,
             'upload': 20 + i / 100, 'ping': 8, 'os': 'Linux & Test', 'browser': 'Browser <test>'}
            for i in range(count)]


def test_subset_matches_original_oldest_first_greedy_selection():
    source = subprocess.check_output(['git', 'show', 'cddb40d:main.py'], text=True)
    tree = ast.parse(source)
    function = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == 'select_bnetza_subset')
    namespace = {'List': List, 'Dict': Dict, 'datetime': datetime, 'combinations': combinations}
    exec(compile(ast.Module(body=[function], type_ignores=[]), 'original', 'exec'), namespace)
    original = namespace['select_bnetza_subset']
    for seed in range(25):
        rng = random.Random(seed)
        measurements = []
        for day in range(20):
            for hour in sorted(rng.sample(range(24), rng.randint(0, 16))):
                measurements.append({'datetime': datetime(2026, 1, 1) + timedelta(days=day, hours=hour)})
        assert select_bnetza_subset(measurements) == original(measurements)


def test_subset_no_valid_day_over_multiple_years():
    data = [{'datetime': datetime(2020, 1, 1) + timedelta(days=day)} for day in range(2000)]
    assert select_bnetza_subset(data) is None


def test_plot_keeps_every_measurement_and_extreme(monkeypatch):
    from matplotlib.figure import Figure
    seen = []
    original = Figure.savefig
    def capture(figure, *args, **kwargs):
        seen.extend(list(line.get_ydata()) for axis in figure.axes for line in axis.lines)
        return original(figure, *args, **kwargs)
    monkeypatch.setattr(Figure, 'savefig', capture)
    data = rows(1000)
    png = render_plot(data, (True, True, True), (12, 5))
    assert len(seen) == 3
    assert all(len(series) == 1000 for series in seen)
    assert min(seen[0]) == 0.01
    with Image.open(io.BytesIO(png)) as image:
        assert image.size == (1800, 750)


def test_pdf_contains_every_row_and_escapes_text(tmp_path):
    data = rows(300)
    content = export_pdf(data)
    pdf = tmp_path / 'report.pdf'
    pdf.write_bytes(content)
    result = subprocess.run(['pdftotext', '-layout', str(pdf), '-'], check=True, capture_output=True, text=True)
    assert 'Anzahl Messungen: 300' in result.stdout
    assert result.stdout.count('01.12.2026') == 300
    assert 'Linux & Test' in result.stdout
    assert 'Browser <test>' in result.stdout
    assert '100.00' in result.stdout
    assert '102.99' in result.stdout
    assert '0.01' in result.stdout


def test_csv_preserves_values_and_row_count():
    import csv
    data = rows(300)
    exported = list(csv.DictReader(io.StringIO(export_csv(data).decode())))
    assert len(exported) == 300
    assert float(exported[150]['Download (Mbit/s)']) == 0.01


def test_worker_allows_event_loop_heartbeat():
    async def exercise():
        task = asyncio.create_task(in_worker(export_pdf, rows(1500)))
        beats = []
        while not task.done():
            beats.append(time.perf_counter())
            await asyncio.sleep(0.01)
        result = await task
        assert result.startswith(b'%PDF')
        assert len(beats) > 5
        assert max(b - a for a, b in zip(beats, beats[1:])) < 0.5
    try:
        asyncio.run(exercise())
    finally:
        shutdown_worker()


def test_worker_recovers_after_a_process_crash():
    import os
    from concurrent.futures.process import BrokenProcessPool
    async def exercise():
        try:
            await in_worker(os._exit, 17)
        except BrokenProcessPool:
            pass
        else:
            raise AssertionError('The test worker should exit abruptly')
        result = await in_worker(export_csv, rows(2))
        assert len(result.decode().splitlines()) == 3
    try:
        asyncio.run(exercise())
    finally:
        shutdown_worker()
