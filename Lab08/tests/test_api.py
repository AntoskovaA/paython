from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from reliable_finance.api import app, get_db_session
from reliable_finance.db_models import Base, Category


@pytest.fixture
def api_client(tmp_path: Path) -> Generator[tuple[TestClient, Session], None, None]:
    db_path = tmp_path / "test_api.db"
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    session = TestingSessionLocal()

    cat_expense = Category(name="Продукти", op_type="expense")
    cat_income = Category(name="Зарплата", op_type="income")
    session.add_all([cat_expense, cat_income])
    session.commit()
    session.refresh(cat_expense)
    session.refresh(cat_income)

    def _override_session() -> Generator[Session, None, None]:
        with TestingSessionLocal() as req_session:
            yield req_session

    app.dependency_overrides[get_db_session] = _override_session
    client = TestClient(app)
    try:
        yield client, session
    finally:
        app.dependency_overrides.clear()
        session.close()
        engine.dispose()


def test_root_and_crud_operations(api_client: tuple[TestClient, Session]) -> None:
    client, session = api_client
    food = session.query(Category).filter(Category.name == "Продукти").first()
    assert food is not None

    root_resp = client.get("/")
    assert root_resp.status_code == 200

    # POST (201 Created)
    create_resp = client.post(
        "/operations",
        json={
            "date": "2026-11-10",
            "amount": 350.0,
            "op_type": "expense",
            "category_id": food.id,
            "description": "Вечеря",
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    op_id = created["id"]
    assert created["amount"] == 350.0

    # GET list & single
    list_resp = client.get("/operations", params={"category_id": food.id})
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1

    # PATCH update
    patch_resp = client.patch(f"/operations/{op_id}", json={"amount": 420.0})
    assert patch_resp.status_code == 200
    assert patch_resp.json()["amount"] == 420.0

    # DELETE (204 No Content)
    del_resp = client.delete(f"/operations/{op_id}")
    assert del_resp.status_code == 204

    # 404 after delete
    not_found_resp = client.patch(f"/operations/{op_id}", json={"amount": 100.0})
    assert not_found_resp.status_code == 404


def test_validation_error_returns_422(api_client: tuple[TestClient, Session]) -> None:
    client, _ = api_client
    bad_resp = client.post(
        "/operations",
        json={
            "date": "2026-11-10",
            "amount": -25.0,
            "op_type": "expense",
            "category_id": 1,
        },
    )
    assert bad_resp.status_code == 422


@pytest.mark.asyncio
async def test_async_httpx_client_statistics(api_client: tuple[TestClient, Session]) -> None:
    client, session = api_client
    salary = session.query(Category).filter(Category.name == "Зарплата").first()
    assert salary is not None

    client.post(
        "/operations",
        json={
            "date": "2026-11-01",
            "amount": 15000.0,
            "op_type": "income",
            "category_id": salary.id,
        },
    )

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        response = await async_client.get("/statistics/balance")
        assert response.status_code == 200
        body = response.json()
        assert body["income"] == pytest.approx(15000.0)
        assert body["balance"] == pytest.approx(15000.0)