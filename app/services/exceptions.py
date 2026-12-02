class WalletError(Exception):
    """Base domain error mapped directly to an HTTP response."""

    def __init__(self, status_code: int, code: str, detail: str) -> None:
        super().__init__(detail)
        self.status_code = status_code
        self.code = code
        self.detail = detail


class AccountNotFoundError(WalletError):
    def __init__(self, account_id: str) -> None:
        super().__init__(
            status_code=404,
            code="account_not_found",
            detail=f"Account '{account_id}' not found",
        )


class InsufficientFundsError(WalletError):
    def __init__(self, account_id: str, balance_paise: int, required_paise: int) -> None:
        super().__init__(
            status_code=409,
            code="insufficient_funds",
            detail=(
                f"Account '{account_id}' has {balance_paise} paise, "
                f"cannot transfer {required_paise} paise"
            ),
        )


class IdempotencyConflictError(WalletError):
    def __init__(self, key: str) -> None:
        super().__init__(
            status_code=409,
            code="idempotency_conflict",
            detail=f"Idempotency-Key '{key}' was already used with a different request payload",
        )


class UserNameTakenError(WalletError):
    def __init__(self, user_name: str) -> None:
        super().__init__(
            status_code=409,
            code="user_name_taken",
            detail=f"Account with user_name '{user_name}' already exists",
        )


class SelfTransferError(WalletError):
    def __init__(self) -> None:
        super().__init__(
            status_code=422,
            code="self_transfer",
            detail="from_account_ref and to_account_ref must refer to different accounts",
        )
