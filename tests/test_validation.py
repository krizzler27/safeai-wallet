from fastapi.testclient import TestClient


def test_account_not_found_returns_404(client: TestClient, create_account) -> None:
    assert client.get("/accounts/missing-id").status_code == 404
    assert (
        client.post("/accounts/missing-id/deposits", json={"amount_paise": 100}).status_code
        == 404
    )

    alice = create_account(initial_balance_paise=500)
    assert (
        client.post(
            "/transfers",
            json={
                "from_account_ref": alice["id"],
                "to_account_ref": "missing-id",
                "amount_paise": 100,
            },
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/transfers",
            json={
                "from_account_ref": "missing-id",
                "to_account_ref": alice["id"],
                "amount_paise": 100,
            },
        ).status_code
        == 404
    )


def test_invalid_amounts_and_self_transfer_rejected(client: TestClient, create_account) -> None:
    assert (
        client.post("/accounts", json={"user_name": "u1", "initial_balance_paise": -1}).status_code
        == 422
    )
    assert (
        client.post("/accounts", json={"user_name": "u2", "initial_balance_paise": 12.5}).status_code
        == 422
    )
    assert client.post("/accounts", json={"user_name": "   "}).status_code == 422

    alice = create_account(initial_balance_paise=500)
    bob = create_account()

    for bad_amount in (0, -50, 10.5, "abc"):
        assert (
            client.post(
                f"/accounts/{alice['id']}/deposits",
                json={"amount_paise": bad_amount},
            ).status_code
            == 422
        )
        assert (
            client.post(
                "/transfers",
                json={
                    "from_account_ref": alice["id"],
                    "to_account_ref": bob["id"],
                    "amount_paise": bad_amount,
                },
            ).status_code
            == 422
        )

    self_tx = client.post(
        "/transfers",
        json={
            "from_account_ref": alice["id"],
            "to_account_ref": alice["id"],
            "amount_paise": 100,
        },
    )
    assert self_tx.status_code == 422

    # Self-transfer mixing id and user_name for the same account is also rejected
    cross_self_tx = client.post(
        "/transfers",
        json={
            "from_account_ref": alice["id"],
            "to_account_ref": alice["user_name"],
            "amount_paise": 100,
        },
    )
    assert cross_self_tx.status_code == 422
    assert cross_self_tx.json()["code"] == "self_transfer"


def test_duplicate_user_name_rejected_with_409(client: TestClient, create_account) -> None:
    create_account(user_name="alice")
    dup = client.post("/accounts", json={"user_name": "alice"})
    assert dup.status_code == 409
    assert dup.json()["code"] == "user_name_taken"
