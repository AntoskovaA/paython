from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


OperationType = Literal["income", "expense"]


class CategoryResponse(BaseModel):
    id: int
    name: str
    op_type: str

    model_config = {"from_attributes": True}


class OperationCreate(BaseModel):
    date: str = Field(min_length=8, max_length=20)
    amount: float = Field(gt=0)
    op_type: OperationType
    category_id: int = Field(gt=0)
    description: str | None = Field(default=None, max_length=255)


class OperationUpdate(BaseModel):
    date: str | None = Field(default=None, min_length=8, max_length=20)
    amount: float | None = Field(default=None, gt=0)
    op_type: OperationType | None = None
    category_id: int | None = Field(default=None, gt=0)
    description: str | None = Field(default=None, max_length=255)


class OperationResponse(BaseModel):
    id: int
    date: str
    amount: float
    op_type: str
    category_id: int
    description: str | None = None

    model_config = {"from_attributes": True}


class TotalsResponse(BaseModel):
    op_type: str
    total: float


class BalanceResponse(BaseModel):
    income: float
    expense: float
    balance: float


class CategoryExpenseItem(BaseModel):
    category: str
    total: float


class MonthlyStatItem(BaseModel):
    month: str
    income: float
    expense: float


class AsyncStatisticsSummary(BaseModel):
    income: float
    expense: float
    balance: float
    categories: list[CategoryExpenseItem]
    monthly: list[MonthlyStatItem]