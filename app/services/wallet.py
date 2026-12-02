from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db.engine import Database
from app.db.models import Account, Audit
from app.services.exceptions import (
    AccountNotFoundError,
    InsufficientFundsError,
    SelfTransferError,
    UserNameTakenError,
)
from app.services.idempotency import run_idempotent


def _resolve_account(session: Session, account_ref: str) -> Account:
    """Look up an Account by UUID id or unique user_name."""
    account = session.scalar(
        select(Account).where(or_(Account.id == account_ref, Account.user_name == account_ref))
    )
    if account is None:
        raise AccountNotFoundError(account_ref)
    return account


class WalletService:
    """Core wallet operations backed by serialized SQLite transactions."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def create_account(self, user_name: str, initial_balance_paise: int = 0) -> dict[str, Any]:
        """Create a new account with a unique user_name and optional non-negative balance."""
        with self.db.write_session() as session:
            existing = session.scalar(select(Account).where(Account.user_name == user_name))
            if existing is not None:
                raise UserNameTakenError(user_name)

            account = Account(user_name=user_name, balance_paise=initial_balance_paise)
            session.add(account)
            session.flush()
            if initial_balance_paise > 0:
                session.add(
                    Audit(
                        type="creation",
                        from_account_id=None,
                        to_account_id=account.id,
                        amount_paise=initial_balance_paise,
                    )
                )
            return {
                "id": account.id,
                "user_name": account.user_name,
                "balance_paise": account.balance_paise,
            }

    def get_account(self, account_ref: str) -> dict[str, Any]:
        """Return an account's current balance by account ID or unique user_name."""
        with self.db.read_session() as session:
            account = _resolve_account(session, account_ref)
            return {
                "id": account.id,
                "user_name": account.user_name,
                "balance_paise": account.balance_paise,
            }

    def deposit(
        self,
        account_ref: str,
        amount_paise: int,
        idempotency_key: str | None = None,
    ) -> tuple[int, dict[str, Any]]:
        """Deposit a positive integer amount of paise into an account (by id or user_name)."""
        endpoint = f"POST /accounts/{account_ref}/deposits"
        payload = {"account_ref": account_ref, "amount_paise": amount_paise}

        with self.db.write_session() as session:
            def _do_deposit() -> dict[str, Any]:
                account = _resolve_account(session, account_ref)
                account.balance_paise += amount_paise
                session.add(
                    Audit(
                        type="deposit",
                        from_account_id=None,
                        to_account_id=account.id,
                        amount_paise=amount_paise,
                    )
                )
                return {
                    "id": account.id,
                    "user_name": account.user_name,
                    "balance_paise": account.balance_paise,
                }

            return run_idempotent(
                session=session,
                endpoint=endpoint,
                idempotency_key=idempotency_key,
                request_payload=payload,
                success_status=200,
                action=_do_deposit,
            )

    def transfer(
        self,
        from_account_ref: str,
        to_account_ref: str,
        amount_paise: int,
        idempotency_key: str | None = None,
    ) -> tuple[int, dict[str, Any]]:
        """Atomically transfer paise between two distinct accounts (by id or user_name)."""
        endpoint = "POST /transfers"
        payload = {
            "from_account_ref": from_account_ref,
            "to_account_ref": to_account_ref,
            "amount_paise": amount_paise,
        }

        with self.db.write_session() as session:
            def _do_transfer() -> dict[str, Any]:
                from_account = _resolve_account(session, from_account_ref)
                to_account = _resolve_account(session, to_account_ref)

                if from_account.id == to_account.id:
                    raise SelfTransferError()

                if from_account.balance_paise < amount_paise:
                    raise InsufficientFundsError(
                        account_id=from_account.id,
                        balance_paise=from_account.balance_paise,
                        required_paise=amount_paise,
                    )

                from_account.balance_paise -= amount_paise
                to_account.balance_paise += amount_paise

                audit = Audit(
                    type="transfer",
                    from_account_id=from_account.id,
                    to_account_id=to_account.id,
                    amount_paise=amount_paise,
                )
                session.add(audit)
                session.flush()

                return {
                    "audit_id": audit.id,
                    "from_account_id": from_account.id,
                    "to_account_id": to_account.id,
                    "amount_paise": amount_paise,
                    "from_balance_paise": from_account.balance_paise,
                    "to_balance_paise": to_account.balance_paise,
                }

            return run_idempotent(
                session=session,
                endpoint=endpoint,
                idempotency_key=idempotency_key,
                request_payload=payload,
                success_status=200,
                action=_do_transfer,
            )
