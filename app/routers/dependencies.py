from fastapi import Header, HTTPException, Request

from app.db.engine import Database


def get_db(request: Request) -> Database:
    """Resolve the application-scoped Database from app state."""
    return request.app.state.db


def normalize_idempotency_key(
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> str | None:
    """Validate and trim an optional Idempotency-Key header."""
    if idempotency_key is None:
        return None
    stripped = idempotency_key.strip()
    if not stripped:
        raise HTTPException(status_code=422, detail="Idempotency-Key header cannot be empty")
    return stripped
