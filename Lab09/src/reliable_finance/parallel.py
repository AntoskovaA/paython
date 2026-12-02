from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from threading import Lock

from reliable_finance.analytics import OperationRecord


def _process_chunk(chunk: list[OperationRecord]) -> tuple[float, float, dict[str, float]]:
    """Функція верхнього рівня для ProcessPoolExecutor: рахує доходи, витрати та витрати по категоріях у шматку."""
    inc = 0.0
    exp = 0.0
    cats: dict[str, float] = {}
    for rec in chunk:
        if rec.op_type == "income":
            inc += rec.amount
        else:
            exp += rec.amount
            cats[rec.category] = cats.get(rec.category, 0.0) + rec.amount
    return inc, exp, cats


def summarize_with_processes(
    records: list[OperationRecord],
    workers: int = 4,
    chunks_count: int = 8,
) -> dict[str, object]:
    """Паралельна агрегація операцій через ProcessPoolExecutor."""
    if not records:
        return {"income": 0.0, "expense": 0.0, "balance": 0.0, "categories": {}}

    step = max(1, (len(records) + chunks_count - 1) // chunks_count)
    chunks = [records[i : i + step] for i in range(0, len(records), step)]

    with ProcessPoolExecutor(max_workers=workers) as executor:
        partial_results = list(executor.map(_process_chunk, chunks))

    total_income = 0.0
    total_expense = 0.0
    merged_cats: dict[str, float] = {}

    for inc, exp, cats in partial_results:
        total_income += inc
        total_expense += exp
        for k, v in cats.items():
            merged_cats[k] = merged_cats.get(k, 0.0) + v

    return {
        "income": total_income,
        "expense": total_expense,
        "balance": total_income - total_expense,
        "categories": merged_cats,
    }


def read_operation_files_parallel(
    file_paths: list[Path],
    workers: int = 4,
) -> tuple[list[str], int]:
    """
    I/O-bound паралельне читання кількох текстових/CSV-файлів операцій через ThreadPoolExecutor
    з безпечним підрахунком оброблених файлів через Lock.
    """
    processed_files = 0
    counter_lock = Lock()
    contents: list[str] = []

    def _read_one(path: Path) -> str:
        nonlocal processed_files
        text = path.read_text(encoding="utf-8")
        with counter_lock:
            processed_files += 1
        return text

    with ThreadPoolExecutor(max_workers=workers) as executor:
        contents = list(executor.map(_read_one, file_paths))

    return contents, processed_files