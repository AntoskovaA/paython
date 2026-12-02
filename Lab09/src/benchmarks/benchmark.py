from __future__ import annotations

from statistics import mean
from time import perf_counter
from typing import Callable

from reliable_finance.analytics import (
    clear_period_cache,
    generate_operations,
    get_cached_period_report,
    summarize_numpy,
    summarize_python_baseline,
)
from reliable_finance.parallel import summarize_with_processes


def measure_mean(fn: Callable[[], object], repeats: int = 3) -> float:
    times: list[float] = []
    for _ in range(repeats):
        start = perf_counter()
        fn()
        times.append(perf_counter() - start)
    return mean(times)


def run_benchmarks() -> None:
    sizes = [10_000, 100_000, 500_000]
    worker_counts = [1, 2, 4]

    for size in sizes:
        records = generate_operations(size)
        base_time = measure_mean(lambda: summarize_python_baseline(records), repeats=3)
        numpy_time = measure_mean(lambda: summarize_numpy(records), repeats=3)

        print(f"\n--- Dataset size: {size} ---")
        print(f"{'Baseline Python':22} | {base_time:8.4f} s | speedup: {base_time / base_time:5.2f}x")
        print(f"{'NumPy vectorized':22} | {numpy_time:8.4f} s | speedup: {base_time / numpy_time:5.2f}x")

        for w in worker_counts:
            proc_time = measure_mean(
                lambda w=w: summarize_with_processes(records, workers=w, chunks_count=max(4, w * 2)),
                repeats=3,
            )
            print(f"{f'ProcessPool (w={w})':22} | {proc_time:8.4f} s | speedup: {base_time / proc_time:5.2f}x")

    # Демонстрація кешування (cold vs warm)
    sample_100k = generate_operations(100_000)
    clear_period_cache()
    t0 = perf_counter()
    get_cached_period_report(sample_100k, "2026-05", version=1)
    cold_time = perf_counter() - t0

    t1 = perf_counter()
    get_cached_period_report(sample_100k, "2026-05", version=1)
    warm_time = perf_counter() - t1
    print(f"\nCache cold: {cold_time:.6f} s | warm: {warm_time:.6f} s | cache_info: {get_cached_period_report}")


if __name__ == "__main__":
    run_benchmarks()