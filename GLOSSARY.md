# Wallet Service

A small wallet service where accounts hold balances in paise and money moves atomically between them.

## Language

**Account**:
A wallet identified by a unique `id` and `user_name`, holding a balance in paise with an optional non-negative initial balance (default `0`).
_Avoid_: User, Customer, Wallet

**Paise**:
The atomic unit of currency, represented strictly as an integer (never a float).
_Avoid_: Amount, Currency, Rupees

**Deposit**:
An operation that credits a strictly positive integer amount of paise into a single Account.
_Avoid_: Top-up, Credit, Fund

**Transfer**:
An atomic movement of a strictly positive integer amount of paise between two distinct Accounts, refused (`409 Conflict`) if the source balance would drop below zero.
_Avoid_: Payment, Transaction, Send

**Audit**:
An immutable record of a new account creation, completed Deposit or Transfer, capturing `type`, source/destination Account IDs, and `amount_paise`.
_Avoid_: Ledger Entry, Log, History

**Idempotency Key**:
A client-supplied token (`Idempotency-Key` header) that ensures repeated identical Deposit or Transfer requests execute at most once and replay the original response.
_Avoid_: Request ID, Correlation ID, Nonce
