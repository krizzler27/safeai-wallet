from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app


def test_concurrent_transfers_conserve_total_balance(client: TestClient, create_account) -> None:
    # Account A starts with 1000 paise; 20 threads each try to transfer 100 paise to B.
    # Exactly 10 must succeed (200) and 10 must be refused (409), with zero lost/created money.
    alice = create_account(initial_balance_paise=1000)
    bob = create_account(initial_balance_paise=0)

    def _attempt_transfer(_i: int) -> int:
        resp = client.post(
            "/transfers",
            json={
                "from_account_ref": alice["id"],
                "to_account_ref": bob["id"],
                "amount_paise": 100,
            },
        )
        return resp.status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        statuses = list(pool.map(_attempt_transfer, range(20)))

    assert statuses.count(200) == 10
    assert statuses.count(409) == 10

    alice_bal = client.get(f"/accounts/{alice['id']}").json()["balance_paise"]
    bob_bal = client.get(f"/accounts/{bob['id']}").json()["balance_paise"]
    assert alice_bal == 0
    assert bob_bal == 1000
    assert alice_bal + bob_bal == 1000


def test_data_and_idempotency_survive_restart(tmp_path: Path) -> None:
    db_url = f"sqlite:///{tmp_path / 'persistent.db'}"

    app1 = create_app(db_url)
    with TestClient(app1) as c1:
        alice = c1.post(
            "/accounts", json={"user_name": "alice", "initial_balance_paise": 1000}
        ).json()
        bob = c1.post("/accounts", json={"user_name": "bob"}).json()
        tx1 = c1.post(
            "/transfers",
            json={
                "from_account_ref": alice["id"],
                "to_account_ref": bob["id"],
                "amount_paise": 350,
            },
            headers={"Idempotency-Key": "persist-tx-1"},
        )
        assert tx1.status_code == 200

    # Simulate process restart with a brand-new app & engine against the same SQLite file
    app2 = create_app(db_url)
    with TestClient(app2) as c2:
        assert c2.get(f"/accounts/{alice['id']}").json()["balance_paise"] == 650
        assert c2.get("/accounts/alice").json()["balance_paise"] == 650
        assert c2.get(f"/accounts/{bob['id']}").json()["balance_paise"] == 350

        # Idempotency key from before restart must still replay without double-charging
        tx2 = c2.post(
            "/transfers",
            json={
                "from_account_ref": alice["id"],
                "to_account_ref": bob["id"],
                "amount_paise": 350,
            },
            headers={"Idempotency-Key": "persist-tx-1"},
        )
        assert tx2.status_code == 200
        assert tx2.json() == tx1.json()
        assert c2.get(f"/accounts/{alice['id']}").json()["balance_paise"] == 650
