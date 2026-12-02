from __future__ import annotations

import asyncio
from collections.abc import Generator
from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from reliable_finance.database import SessionLocal, engine
from reliable_finance.db_models import Base, FinancialOperation
from reliable_finance.external_api import gather_statistics_concurrently
from reliable_finance.repositories import CategoryRepository, FinancialOperationRepository
from reliable_finance.schemas import (
    AsyncStatisticsSummary,
    BalanceResponse,
    CategoryExpenseItem,
    MonthlyStatItem,
    OperationCreate,
    OperationResponse,
    OperationUpdate,
    TotalsResponse,
)

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Financial Tracker REST API",
    version="1.0.0",
    description="Асинхронний REST API фінансового трекера (Варіант 12)",
)


def get_db_session() -> Generator[Session, None, None]:
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@app.get("/")
async def root() -> dict[str, str]:
    return {"status": "ok", "service": "Financial Tracker API"}


@app.get("/operations", response_model=list[OperationResponse])
async def list_operations(
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    category_id: int | None = Query(default=None, gt=0),
    session: Session = Depends(get_db_session),
) -> list[FinancialOperation]:
    repo = FinancialOperationRepository(session)
    if start_date and end_date:
        ops = repo.filter_by_date_range(start_date, end_date)
    else:
        ops = repo.get_all()

    if category_id is not None:
        ops = [op for op in ops if op.category_id == category_id]
    return ops


@app.post(
    "/operations",
    response_model=OperationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_operation(
    payload: OperationCreate,
    session: Session = Depends(get_db_session),
) -> FinancialOperation:
    cat_repo = CategoryRepository(session)
    category = cat_repo.get_by_id(payload.category_id)
    if category is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Категорію з id={payload.category_id} не знайдено",
        )

    op = FinancialOperation(
        date=payload.date,
        amount=payload.amount,
        op_type=payload.op_type,
        category_id=payload.category_id,
        description=payload.description,
    )
    session.add(op)
    session.commit()
    session.refresh(op)
    return op


@app.patch("/operations/{operation_id}", response_model=OperationResponse)
async def update_operation(
    operation_id: int,
    payload: OperationUpdate,
    session: Session = Depends(get_db_session),
) -> FinancialOperation:
    repo = FinancialOperationRepository(session)
    operation = repo.get_by_id(operation_id)
    if operation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Операцію з id={operation_id} не знайдено",
        )

    updates = payload.model_dump(exclude_unset=True)
    if "category_id" in updates and updates["category_id"] is not None:
        cat_repo = CategoryRepository(session)
        if cat_repo.get_by_id(updates["category_id"]) is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Категорію з id={updates['category_id']} не знайдено",
            )

    for field, value in updates.items():
        setattr(operation, field, value)

    session.commit()
    session.refresh(operation)
    return operation


@app.delete("/operations/{operation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_operation(
    operation_id: int,
    session: Session = Depends(get_db_session),
) -> None:
    repo = FinancialOperationRepository(session)
    deleted = repo.delete(operation_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Операцію з id={operation_id} не знайдено",
        )


@app.get("/statistics/income", response_model=TotalsResponse)
async def get_income_total(session: Session = Depends(get_db_session)) -> TotalsResponse:
    repo = FinancialOperationRepository(session)
    return TotalsResponse(op_type="income", total=repo.total_by_type("income"))


@app.get("/statistics/expenses", response_model=TotalsResponse)
async def get_expenses_total(session: Session = Depends(get_db_session)) -> TotalsResponse:
    repo = FinancialOperationRepository(session)
    return TotalsResponse(op_type="expense", total=repo.total_by_type("expense"))


@app.get("/statistics/balance", response_model=BalanceResponse)
async def get_balance(session: Session = Depends(get_db_session)) -> BalanceResponse:
    repo = FinancialOperationRepository(session)
    income = repo.total_by_type("income")
    expense = repo.total_by_type("expense")
    return BalanceResponse(income=income, expense=expense, balance=income - expense)


@app.get("/statistics/categories", response_model=list[CategoryExpenseItem])
async def get_expenses_by_category(
    session: Session = Depends(get_db_session),
) -> list[CategoryExpenseItem]:
    repo = FinancialOperationRepository(session)
    rows = repo.expenses_by_category()
    return [CategoryExpenseItem(category=name, total=total) for name, total in rows]


@app.get("/statistics/monthly", response_model=list[MonthlyStatItem])
async def get_monthly_statistics(
    session: Session = Depends(get_db_session),
) -> list[MonthlyStatItem]:
    repo = FinancialOperationRepository(session)
    rows = repo.monthly_statistics()
    return [
        MonthlyStatItem(month=month, income=inc, expense=exp)
        for month, inc, exp in rows
    ]


@app.get("/statistics/concurrent-summary", response_model=AsyncStatisticsSummary)
async def get_concurrent_statistics_summary(
    request: Request,
    session: Session = Depends(get_db_session),
) -> AsyncStatisticsSummary:
    """
    Асинхронний ендпоінт, який формує зведену статистику через паралельні HTTP-запити
    (Task + gather + Semaphore + retry + timeout) з fallback на прямий виклик репозиторію,
    якщо сервер ще не слухає зовнішній порт.
    """
    base_url = str(request.base_url).rstrip("/")
    try:
        data = await gather_statistics_concurrently(base_url=base_url)
        return AsyncStatisticsSummary(
            income=float(data["income"]["total"]),
            expense=float(data["expenses"]["total"]),
            balance=float(data["balance"]["balance"]),
            categories=[CategoryExpenseItem(**item) for item in data["categories"]],
            monthly=[MonthlyStatItem(**item) for item in data["monthly"]],
        )
    except asyncio.TimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Перевищено час очікування асинхронного формування статистики",
        ) from exc
    except Exception:
        repo = FinancialOperationRepository(session)
        income = repo.total_by_type("income")
        expense = repo.total_by_type("expense")
        return AsyncStatisticsSummary(
            income=income,
            expense=expense,
            balance=income - expense,
            categories=[
                CategoryExpenseItem(category=name, total=total)
                for name, total in repo.expenses_by_category()
            ],
            monthly=[
                MonthlyStatItem(month=m, income=i, expense=e)
                for m, i, e in repo.monthly_statistics()
            ],
        )