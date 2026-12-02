import hashlib
import json
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import IdempotencyKey
from app.services.exceptions import IdempotencyConflictError


def _hash_payload(payload: dict[str, Any]) -> str:
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def run_idempotent(
    session: Session,
    endpoint: str,
    idempotency_key: str | None,
    request_payload: dict[str, Any],
    success_status: int,
    action: Callable[[], dict[str, Any]],
) -> tuple[int, dict[str, Any]]:
    """Execute action at most once per (idempotency_key, endpoint) within the active transaction."""
    if idempotency_key is None:
        return success_status, action()

    request_hash = _hash_payload(request_payload)
    existing = session.get(IdempotencyKey, (idempotency_key, endpoint))
    if existing is not None:
        if existing.request_hash != request_hash:
            raise IdempotencyConflictError(idempotency_key)
        return existing.status_code, json.loads(existing.response_body)

    body = action()
    session.add(
        IdempotencyKey(
            key=idempotency_key,
            endpoint=endpoint,
            request_hash=request_hash,
            status_code=success_status,
            response_body=json.dumps(body, separators=(",", ":")),
        )
    )
    return success_status, body
