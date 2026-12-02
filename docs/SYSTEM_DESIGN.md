# System Design — SafeAI Wallet API

A small, correctness-focused wallet service where accounts hold integer balances in **paise** and money moves atomically between them.

## 1. Architecture & Module Boundaries

The codebase is split into three clean layers with explicit imports:

- **HTTP Layer (`app/routers/`, `app/schemas.py`, `app/main.py`):**
  - Parses and validates JSON payloads (`int` paise, non-blank `user_name`, no self-transfers).
  - Normalizes the optional `Idempotency-Key` header.
  - Translates domain `WalletError` exceptions into structured JSON responses (`{"code": "...", "detail": "..."}`).
- **Domain / Service Layer (`app/services/`):**
  - `wallet.py`: Pure business logic (`create_account`, `get_account`, `deposit`, `transfer`), completely decoupled from FastAPI/HTTP.
  - `idempotency.py`: Atomic in-transaction `run_idempotent(...)` helper.
  - `exceptions.py`: Explicit domain errors (`AccountNotFoundError`, `InsufficientFundsError`, `IdempotencyConflictError`, `UserNameTakenError`).
- **Persistence Layer (`app/db/`):**
  - `engine.py`: SQLAlchemy engine, SQLite `PRAGMA` configuration, and `read_session()` / `write_session()` context managers.
  - `models.py`: `Account`, `Audit`, and `IdempotencyKey` ORM models.

## 2. Database Schema (SQLite)

| Table | Purpose | Key Columns |
| --- | --- | --- |
| `accounts` | Current wallet balances | `id` (UUID PK), `user_name` (unique, indexed), `balance_paise` (int), `created_at` |
| `audits` | Immutable money-movement log | `id` (UUID PK), `type` (`creation` \| `deposit` \| `transfer`), `from_account_id` (nullable FK), `to_account_id` (FK), `amount_paise`, `created_at` |
| `idempotency_keys` | Deduplication & replay store | `(key, endpoint)` (composite PK), `request_hash` (SHA-256), `status_code`, `response_body`, `created_at` |

**Why no DB `CHECK (balance_paise >= 0)` constraint?**
Non-negative balance enforcement on transfers is handled in `WalletService.transfer` rather than a rigid schema constraint, keeping the table open for future features like penalties or overdrafts without requiring a migration.

## 3. Concurrency & Durability

- **Write serialization (`BEGIN IMMEDIATE`):** Write operations use `write_session()`, which tags connections with `execution_options(immediate=True)` so `_begin_transaction` issues `BEGIN IMMEDIATE`. Concurrent writers queue cleanly up to `timeout=15` seconds instead of failing mid-transaction on `DEFERRED` read→write lock upgrades (`SQLITE_BUSY`).
- **Read safety (`PRAGMA query_only=ON`):** Read operations use `read_session()`, which sets `PRAGMA query_only=ON` before `BEGIN` so reads cannot accidentally mutate data.
- **Durability (`WAL` + `synchronous=FULL`):** `journal_mode=WAL` allows concurrent reads alongside writes, and `synchronous=FULL` ensures committed wallet transactions survive power loss.

## 4. Idempotency Flow

`POST /accounts/{account_ref}/deposits` and `POST /transfers` accept an optional `Idempotency-Key` header. (`account_ref`, `from_account_ref`, and `to_account_ref` each accept either an account UUID `id` or `user_name`.)

1. Inside the **same `BEGIN IMMEDIATE` transaction** as the balance update, `run_idempotent` hashes the canonical JSON request payload (SHA-256) and looks up `(key, endpoint)` in `idempotency_keys`.
2. **Not found:** Executes the operation, inserts the `IdempotencyKey` row in the same transaction, and commits.
3. **Found + same `request_hash`:** Skips execution and replays the stored `status_code` and `response_body`.
4. **Found + different `request_hash`:** Raises `409 Conflict` (`idempotency_conflict`) to catch client key-reuse bugs.
5. **Refused operation (`404` / `409 insufficient_funds`):** The transaction rolls back cleanly — no balance changes and no idempotency record saved.

Running idempotency inside the database transaction eliminates the race condition and crash-window double-charge risks of external middleware.

## 5. Error Semantics

| Status | Code | When |
| --- | --- | --- |
| `404` | `account_not_found` | Account ID or `user_name` does not exist |
| `409` | `insufficient_funds` | Transfer would take source balance below `0` |
| `409` | `user_name_taken` | Account creation with an existing `user_name` |
| `409` | `idempotency_conflict` | Same `Idempotency-Key` reused with a different payload |
| `422` | *(FastAPI validation)* | Non-integer/non-positive amount, self-transfer, blank `user_name`, or empty `Idempotency-Key` |

## 6. What I'd Change for Production

- **Database:** Migrate from SQLite to PostgreSQL using `SELECT ... FOR UPDATE` (ordered by `account_id` to prevent deadlocks) so writes on unrelated accounts execute in parallel rather than serializing on a single DB write lock.
- **Idempotency TTL:** Add a background cleanup job to expire old `idempotency_keys` rows (e.g., after 24–72 hours).
- **Lock timeout handling:** Catch `OperationalError` on lock timeouts and return `503 Service Unavailable` with a `Retry-After` hint.
