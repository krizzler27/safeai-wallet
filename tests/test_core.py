from fastapi.testclient import TestClient


def test_create_deposit_read_and_valid_transfer(client: TestClient, create_account) -> None:
    alice = create_account(user_name="alice")
    assert alice["user_name"] == "alice"
    assert alice["balance_paise"] == 0

    bob = create_account(user_name="bob", initial_balance_paise=250)
    assert bob["balance_paise"] == 250

    # Lookup works by both account ID and unique user_name
    assert client.get("/accounts/alice").json()["id"] == alice["id"]

    # Deposit and transfer also work using user_name as account_ref
    dep_by_name = client.post("/accounts/alice/deposits", json={"amount_paise": 500})
    assert dep_by_name.status_code == 200
    assert dep_by_name.json()["balance_paise"] == 500

    dep = client.post(f"/accounts/{alice['id']}/deposits", json={"amount_paise": 500})
    assert dep.status_code == 200
    assert dep.json()["balance_paise"] == 1000

    tx = client.post(
        "/transfers",
        json={
            "from_account_ref": "alice",
            "to_account_ref": bob["id"],
            "amount_paise": 400,
        },
    )
    assert tx.status_code == 200
    body = tx.json()
    assert body["from_balance_paise"] == 600
    assert body["to_balance_paise"] == 650

    assert client.get(f"/accounts/{alice['id']}").json()["balance_paise"] == 600
    assert client.get(f"/accounts/{bob['id']}").json()["balance_paise"] == 650


def test_transfer_refused_when_insufficient_funds(client: TestClient, create_account) -> None:
    alice = create_account(initial_balance_paise=300)
    bob = create_account(initial_balance_paise=100)

    tx = client.post(
        "/transfers",
        json={
            "from_account_ref": alice["id"],
            "to_account_ref": bob["id"],
            "amount_paise": 301,
        },
    )
    assert tx.status_code == 409
    assert tx.json()["code"] == "insufficient_funds"

    # Balances must remain untouched
    assert client.get(f"/accounts/{alice['id']}").json()["balance_paise"] == 300
    assert client.get(f"/accounts/{bob['id']}").json()["balance_paise"] == 100


def test_transfer_exact_balance_leaves_zero(client: TestClient, create_account) -> None:
    alice = create_account(initial_balance_paise=500)
    bob = create_account()

    tx = client.post(
        "/transfers",
        json={
            "from_account_ref": alice["id"],
            "to_account_ref": bob["id"],
            "amount_paise": 500,
        },
    )
    assert tx.status_code == 200
    assert tx.json()["from_balance_paise"] == 0
    assert tx.json()["to_balance_paise"] == 500
