from __future__ import annotations

from pathlib import Path
import pytest

from reliable_finance.analytics import (
    clear_period_cache,
    generate_operations,
    get_cached_period_report,
    summarize_numpy,
    summarize_python_baseline,
)
from reliable_finance.parallel import read_operation_files_parallel, summarize_with_processes


def test_numpy_matches_python_baseline() -> None:
    records = generate_operations(2_000, seed=123)
    base = summarize_python_baseline(records)
    opt = summarize_numpy(records)

    assert opt["income"] == pytest.approx(base["income"])
    assert opt["expense"] == pytest.approx(base["expense"])
    assert opt["balance"] == pytest.approx(base["balance"])
    assert set(opt["categories"].keys()) == set(base["categories"].keys())
    for cat, val in base["categories"].items():
        assert opt["categories"][cat] == pytest.approx(val)


def test_process_pool_matches_baseline() -> None:
    records = generate_operations(1_000, seed=77)
    base = summarize_python_baseline(records)
    proc = summarize_with_processes(records, workers=2, chunks_count=4)

    assert proc["income"] == pytest.approx(base["income"])
    assert proc["expense"] == pytest.approx(base["expense"])
    assert proc["balance"] == pytest.approx(base["balance"])


def test_parallel_file_reader_with_lock(tmp_path: Path) -> None:
    files = []
    for idx in range(5):
        p = tmp_path / f"ops_{idx}.csv"
        p.write_text(f"2026-10-0{idx+1},Продукти,{100 * (idx + 1)},expense\n", encoding="utf-8")
        files.append(p)

    contents, count = read_operation_files_parallel(files, workers=3)
    assert len(contents) == 5
    assert count == 5


def test_cache_and_invalidation_by_version() -> None:
    clear_period_cache()
    records = generate_operations(500, seed=10)
    r1 = get_cached_period_report(records, "2026-03", version=1)
    r2 = get_cached_period_report(records, "2026-03", version=1)
    assert r1 == r2

    # Зміна версії сигналізує про оновлення даних і дає новий результат для оновленого набору
    updated_records = [*records, records[0].__class__("2026-03-15", "Зарплата", 5000.0, "income")]
    r3 = get_cached_period_report(updated_records, "2026-03", version=2)
    assert r3[0] == pytest.approx(r1[0] + 5000.0)