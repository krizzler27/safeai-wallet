from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from app.db.engine import Database
from app.routers.dependencies import get_db, normalize_idempotency_key
from app.schemas import (
    AccountResponse,
    CreateAccountRequest,
    DepositRequest,
    ErrorResponse,
    TransferRequest,
    TransferResponse,
)
from app.services.wallet import WalletService

router = APIRouter(tags=["wallet"])


@router.post(
    "/accounts",
    response_model=AccountResponse,
    status_code=201,
    responses={409: {"model": ErrorResponse}},
)
def create_account(
    payload: CreateAccountRequest,
    db: Database = Depends(get_db),
) -> dict:
    return WalletService(db).create_account(
        user_name=payload.user_name,
        initial_balance_paise=payload.initial_balance_paise,
    )


# Note: account_ref (and from_account_ref / to_account_ref) can be either an account UUID `id` or `user_name`.
@router.get(
    "/accounts/{account_ref}",
    response_model=AccountResponse,
    responses={404: {"model": ErrorResponse}},
)
def get_account(
    account_ref: str,
    db: Database = Depends(get_db),
) -> dict:
    """Read an account balance by account ID or unique user_name."""
    return WalletService(db).get_account(account_ref)


@router.post(
    "/accounts/{account_ref}/deposits",
    response_model=AccountResponse,
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
def deposit(
    account_ref: str,
    payload: DepositRequest,
    idempotency_key: str | None = Depends(normalize_idempotency_key),
    db: Database = Depends(get_db),
) -> JSONResponse:
    """Deposit paise into an account identified by account ID or unique user_name."""
    status_code, body = WalletService(db).deposit(
        account_ref=account_ref,
        amount_paise=payload.amount_paise,
        idempotency_key=idempotency_key,
    )
    return JSONResponse(status_code=status_code, content=body)


@router.post(
    "/transfers",
    response_model=TransferResponse,
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
def transfer(
    payload: TransferRequest,
    idempotency_key: str | None = Depends(normalize_idempotency_key),
    db: Database = Depends(get_db),
) -> JSONResponse:
    """Transfer paise between two distinct accounts (each identified by ID or user_name)."""
    status_code, body = WalletService(db).transfer(
        from_account_ref=payload.from_account_ref,
        to_account_ref=payload.to_account_ref,
        amount_paise=payload.amount_paise,
        idempotency_key=idempotency_key,
    )
    return JSONResponse(status_code=status_code, content=body)
