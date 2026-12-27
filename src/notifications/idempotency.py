import hashlib
import json

from src.notifications.schemas import NotificationRequest

class IdempotencyConflictError(Exception):
    """Same key was used with a different request payload."""

def compute_request_hash(payload: NotificationRequest) -> str:
    request_data = payload.model_dump(mode="json", exclude={"idempotency_key"})
    canonical_json = json.dumps(
        request_data,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(canonical_json).hexdigest()