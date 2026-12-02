from __future__ import annotations

import asyncio
from typing import Any
import httpx


async def fetch_json_with_retry(
    client: httpx.AsyncClient,
    url: str,
    semaphore: asyncio.Semaphore,
    attempts: int = 3,
    backoff_base: float = 0.2,
) -> Any:
    """
    Виконує асинхронний GET-запит через httpx.AsyncClient з обмеженням
    одночасних запитів (Semaphore) та повторними спробами (retry + backoff).
    """
    async with semaphore:
        for attempt in range(1, attempts + 1):
            try:
                response = await client.get(url)
                response.raise_for_status()
                return response.json()
            except (httpx.RequestError, httpx.HTTPStatusError):
                if attempt == attempts:
                    raise
                await asyncio.sleep(backoff_base * attempt)

    raise RuntimeError("Неочікуваний стан циклу повторних спроб")


async def gather_statistics_concurrently(
    base_url: str,
    max_concurrency: int = 3,
    request_timeout: float = 5.0,
    total_timeout: float = 10.0,
) -> dict[str, Any]:
    """
    Паралельно отримує кілька видів статистики через asyncio.Task та asyncio.gather(),
    обмежуючи паралелізм через Semaphore і контролюючи час виконання через wait_for/timeout.
    """
    semaphore = asyncio.Semaphore(max_concurrency)
    endpoints = {
        "income": f"{base_url}/statistics/income",
        "expenses": f"{base_url}/statistics/expenses",
        "balance": f"{base_url}/statistics/balance",
        "categories": f"{base_url}/statistics/categories",
        "monthly": f"{base_url}/statistics/monthly",
    }

    async def _run_all() -> dict[str, Any]:
        async with httpx.AsyncClient(timeout=request_timeout) as client:
            tasks = {
                key: asyncio.create_task(
                    fetch_json_with_retry(client, url, semaphore)
                )
                for key, url in endpoints.items()
            }
            gathered = await asyncio.gather(*tasks.values())
            return dict(zip(tasks.keys(), gathered))

    return await asyncio.wait_for(_run_all(), timeout=total_timeout)