from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import random
import numpy as np


@dataclass(frozen=True)
class OperationRecord:
    date: str
    category: str
    amount: float
    op_type: str  # "income" або "expense"


def generate_operations(count: int, seed: int = 42) -> list[OperationRecord]:
    """Генерує тестовий набір фінансових операцій для профілювання та бенчмарків."""
    rng = random.Random(seed)
    categories_expense = ["Продукти", "Транспорт", "Кафе", "Комуналка", "Розваги"]
    categories_income = ["Зарплата", "Фриланс", "Стипендія"]
    months = [f"2026-{m:02d}" for m in range(1, 13)]

    records: list[OperationRecord] = []
    for i in range(count):
        is_income = i % 5 == 0
        op_type = "income" if is_income else "expense"
        category = rng.choice(categories_income if is_income else categories_expense)
        month = rng.choice(months)
        day = rng.randint(1, 28)
        date_str = f"{month}-{day:02d}"
        amount = round(rng.uniform(50.0, 15000.0 if is_income else 3000.0), 2)
        records.append(
            OperationRecord(
                date=date_str,
                category=category,
                amount=amount,
                op_type=op_type,
            )
        )
    return records


def summarize_python_baseline(records: list[OperationRecord]) -> dict[str, object]:
    """Baseline-реалізація на чистих циклах Python: доходи, витрати, баланс, категорії, місяці."""
    total_income = 0.0
    total_expense = 0.0
    by_category: dict[str, float] = {}
    by_month: dict[str, list[float]] = {}

    for rec in records:
        month_key = rec.date[:7]
        if month_key not in by_month:
            by_month[month_key] = [0.0, 0.0]

        if rec.op_type == "income":
            total_income += rec.amount
            by_month[month_key][0] += rec.amount
        else:
            total_expense += rec.amount
            by_month[month_key][1] += rec.amount
            by_category[rec.category] = by_category.get(rec.category, 0.0) + rec.amount

    return {
        "income": total_income,
        "expense": total_expense,
        "balance": total_income - total_expense,
        "categories": by_category,
        "monthly": {m: (vals[0], vals[1]) for m, vals in sorted(by_month.items())},
    }


def summarize_numpy(records: list[OperationRecord]) -> dict[str, object]:
    """Векторизована реалізація числових агрегацій через NumPy."""
    if not records:
        return {
            "income": 0.0,
            "expense": 0.0,
            "balance": 0.0,
            "categories": {},
            "monthly": {},
        }

    amounts = np.array([r.amount for r in records], dtype=np.float64)
    is_income = np.array([r.op_type == "income" for r in records], dtype=bool)
    is_expense = ~is_income

    total_income = float(amounts[is_income].sum()) if np.any(is_income) else 0.0
    total_expense = float(amounts[is_expense].sum()) if np.any(is_expense) else 0.0

    categories_arr = np.array([r.category for r in records], dtype=object)
    by_category: dict[str, float] = {}
    expense_cats = np.unique(categories_arr[is_expense])
    for cat in expense_cats:
        mask = is_expense & (categories_arr == cat)
        by_category[str(cat)] = float(amounts[mask].sum())

    months_arr = np.array([r.date[:7] for r in records], dtype=object)
    by_month: dict[str, tuple[float, float]] = {}
    for month in sorted(np.unique(months_arr)):
        m_mask = months_arr == month
        inc_m = float(amounts[m_mask & is_income].sum())
        exp_m = float(amounts[m_mask & is_expense].sum())
        by_month[str(month)] = (inc_m, exp_m)

    return {
        "income": total_income,
        "expense": total_expense,
        "balance": total_income - total_expense,
        "categories": by_category,
        "monthly": by_month,
    }


@lru_cache(maxsize=64)
def _cached_period_report_impl(
    period_prefix: str,
    version: int,
    records_tuple: tuple[OperationRecord, ...],
) -> tuple[float, float, float]:
    """Кешований звіт за префіксом дати ('YYYY-MM' або 'YYYY'). Зміна version інвалідує кеш."""
    inc = 0.0
    exp = 0.0
    for rec in records_tuple:
        if rec.date.startswith(period_prefix):
            if rec.op_type == "income":
                inc += rec.amount
            else:
                exp += rec.amount
    return (inc, exp, inc - exp)


def get_cached_period_report(
    records: list[OperationRecord],
    period_prefix: str,
    version: int,
) -> tuple[float, float, float]:
    return _cached_period_report_impl(period_prefix, version, tuple(records))


def clear_period_cache() -> None:
    _cached_period_report_impl.cache_clear()