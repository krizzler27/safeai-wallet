from fastapi.testclient import TestClient


def test_idempotent_transfer_and_deposit_replay_and_conflict(
    client: TestClient, create_account
) -> None:
    alice = create_account(initial_balance_paise=1000)
    bob = create_account()

    # Idempotent deposit sent twice
    dep_headers = {"Idempotency-Key": "dep-1"}
    d1 = client.post(
        f"/accounts/{alice['id']}/deposits",
        json={"amount_paise": 500},
        headers=dep_headers,
    )
    d2 = client.post(
        f"/accounts/{alice['id']}/deposits",
        json={"amount_paise": 500},
        headers=dep_headers,
    )
    assert d1.status_code == 200
    assert d2.status_code == 200
    assert d2.json() == d1.json()
    assert client.get(f"/accounts/{alice['id']}").json()["balance_paise"] == 1500

    # Idempotent transfer sent twice
    tx_headers = {"Idempotency-Key": "tx-1"}
    payload = {
        "from_account_ref": alice["id"],
        "to_account_ref": bob["id"],
        "amount_paise": 400,
    }
    t1 = client.post("/transfers", json=payload, headers=tx_headers)
    t2 = client.post("/transfers", json=payload, headers=tx_headers)
    assert t1.status_code == 200
    assert t2.status_code == 200
    assert t2.json() == t1.json()
    assert client.get(f"/accounts/{alice['id']}").json()["balance_paise"] == 1100
    assert client.get(f"/accounts/{bob['id']}").json()["balance_paise"] == 400

    # Reusing the same Idempotency-Key with a different payload must be rejected
    conflict = client.post(
        "/transfers",
        json={
            "from_account_ref": alice["id"],
            "to_account_ref": bob["id"],
            "amount_paise": 401,
        },
        headers=tx_headers,
    )
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "idempotency_conflict"
    assert client.get(f"/accounts/{alice['id']}").json()["balance_paise"] == 1100

    # Empty Idempotency-Key header is rejected
    empty_key = client.post(
        "/transfers",
        json=payload,
        headers={"Idempotency-Key": "   "},
    )
    assert empty_key.status_code == 422
