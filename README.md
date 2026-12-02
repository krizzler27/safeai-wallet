# SafeAI Wallet API

Take-home project for **SafeAI**: a small, correctness-focused wallet service where accounts hold integer balances in **paise** and money moves atomically between them.

## Setup

Requires [uv](https://docs.astral.sh/uv/). Install dependencies (including `pytest` / `httpx` for tests):

```bash
uv sync --extra dev
```

## Run

```bash
uv run uvicorn app.main:app --reload
```

Interactive API docs are available at `http://127.0.0.1:8000/docs`.

## Test

```bash
uv run pytest -v
```

See [docs/SYSTEM_DESIGN.md](docs/SYSTEM_DESIGN.md) for architecture, concurrency, and idempotency details.

## API Overview

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/accounts` | Create an account (`{"user_name": "alice", "initial_balance_paise": 0}`) |
| `GET` | `/accounts/{account_ref}` | Read account balance in paise by account ID or `user_name` |
| `POST` | `/accounts/{account_ref}/deposits` | Deposit positive integer paise by account ID or `user_name` (supports `Idempotency-Key`) |
| `POST` | `/transfers` | Atomically transfer paise between two distinct accounts (`from_account_ref`, `to_account_ref`: each can be ID or `user_name`; supports `Idempotency-Key`) |

## How It Works

```mermaid
flowchart TD
    A["Client Request"] --> B["FastAPI Router (Pydantic Validation)"]
    B --> C["WalletService"]
    C --> D{"Read or Write?"}
    D -- "GET" --> E["read_session (BEGIN + query_only=ON)"]
    E --> F["Return Account Balance"]
    D -- "POST" --> G["write_session (BEGIN IMMEDIATE)"]
    G --> H{"Idempotency-Key?"}
    H -- "Found & Same Hash" --> I["Replay Saved Response"]
    H -- "Found & Diff Hash" --> J["409 idempotency_conflict"]
    H -- "New or Omitted" --> K["Check Accounts & Balance >= Amount"]
    K -- "Insufficient Funds" --> L["Rollback & 409 insufficient_funds"]
    K -- "Valid" --> M["Update Balances + Insert Audit + Save Key"]
    M --> N["Commit & Return 200/201"]
```

### Key Design Choices
- **SQLite + SQLAlchemy (`WAL` + `timeout=15` + `BEGIN IMMEDIATE`):** Write transactions acquire the SQLite write lock upfront so concurrent transfers serialize cleanly without `SQLITE_BUSY` upgrade deadlocks.
- **Audit trail (`audits` table):** Every deposit and transfer writes an immutable audit record in the same transaction as the balance update.
- **Idempotency (`idempotency_keys` table):** Optional `Idempotency-Key` header on deposits and transfers replays exact responses and returns `409 Conflict` if reused with a different payload.

## How I'd Extend This for Production

- **SQLite → PostgreSQL (MVCC):** Migrate from SQLite to PostgreSQL—leveraging PostgreSQL's built-in MVCC and row-level locks (`SELECT ... FOR UPDATE`, ordered by account ID to prevent deadlocks)—so concurrent writes across unrelated accounts run in parallel rather than serializing on a single database write lock.
- **Idempotency Key TTL:** Expire and clean up old `idempotency_keys` rows (e.g., after 24–72 hours) so the table does not grow unbounded.
- **Redis for Idempotency / Read Caching:** Use Redis as a fast in-memory store for idempotency-key lookups and hot balance reads to reduce latency and database load.
- **Penalties & Overdrafts:** Because `accounts.balance_paise` intentionally avoids a rigid DB `CHECK (>= 0)` constraint, overdraft limits or penalty fees can be added cleanly in `WalletService` without a schema migration.
