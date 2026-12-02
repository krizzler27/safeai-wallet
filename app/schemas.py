from typing import Self

from pydantic import BaseModel, Field, field_validator, model_validator


class CreateAccountRequest(BaseModel):
    """Request payload for creating a wallet account."""

    user_name: str = Field(min_length=1, max_length=64)
    initial_balance_paise: int = Field(default=0, ge=0)

    @field_validator("user_name")
    @classmethod
    def validate_user_name(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("user_name cannot be blank")
        return stripped


class AccountResponse(BaseModel):
    """Response payload representing an account and its current balance."""

    id: str
    user_name: str
    balance_paise: int


class DepositRequest(BaseModel):
    """Request payload for depositing paise into an account."""

    amount_paise: int = Field(gt=0)


class TransferRequest(BaseModel):
    """Request payload for transferring paise between two distinct accounts."""

    from_account_ref: str = Field(min_length=1, description="Source account ID or user_name")
    to_account_ref: str = Field(min_length=1, description="Destination account ID or user_name")
    amount_paise: int = Field(gt=0)

    @model_validator(mode="after")
    def validate_distinct_accounts(self) -> Self:
        """Reject obvious self-transfers."""
        if self.from_account_ref == self.to_account_ref:
            raise ValueError("from_account_ref and to_account_ref must be different")
        return self


class TransferResponse(BaseModel):
    """Response payload for a completed transfer."""

    audit_id: str
    from_account_id: str
    to_account_id: str
    amount_paise: int
    from_balance_paise: int
    to_balance_paise: int


class ErrorResponse(BaseModel):
    """Structured error response."""

    code: str
    detail: str
