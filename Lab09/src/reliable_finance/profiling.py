from __future__ import annotations

import cProfile
import pstats
import tracemalloc

from reliable_finance.analytics import generate_operations, summarize_numpy, summarize_python_baseline


def run_cprofile_and_memory(sample_size: int = 100_000) -> None:
    """Виконує профілювання часу (cProfile) та пікової пам'яті (tracemalloc) для baseline і NumPy."""
    records = generate_operations(sample_size)

    tracemalloc.start()
    profiler = cProfile.Profile()
    profiler.enable()
    baseline_res = summarize_python_baseline(records)
    profiler.disable()
    _, peak_baseline = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    print("=== cProfile (top 10 by cumtime) ===")
    stats = pstats.Stats(profiler).sort_stats("cumtime")
    stats.print_stats(10)
    print(f"Baseline peak memory: {peak_baseline / 1024 / 1024:.2f} MB (balance={baseline_res['balance']:.2f})")

    tracemalloc.start()
    numpy_res = summarize_numpy(records)
    _, peak_numpy = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(f"NumPy peak memory:    {peak_numpy / 1024 / 1024:.2f} MB (balance={numpy_res['balance']:.2f})")


if __name__ == "__main__":
    run_cprofile_and_memory(100_000)