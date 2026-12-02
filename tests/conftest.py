from itertools import count
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path):
    db_file = tmp_path / "test_wallet.db"
    app = create_app(f"sqlite:///{db_file}")
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def create_account(client: TestClient):
    counter = count(1)

    def _create(
        user_name: str | None = None,
        initial_balance_paise: int | None = None,
    ) -> dict:
        payload: dict = {"user_name": user_name or f"user-{next(counter)}"}
        if initial_balance_paise is not None:
            payload["initial_balance_paise"] = initial_balance_paise
        resp = client.post("/accounts", json=payload)
        assert resp.status_code == 201, resp.text
        return resp.json()

    return _create
