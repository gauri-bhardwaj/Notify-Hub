"""API key authentication."""

import secrets

from fastapi import Header, HTTPException, status

from src.config import API_KEY_TO_CLIENT


def get_client_id(
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> str:
    if x_api_key is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key",
        )

    for key, client_id in API_KEY_TO_CLIENT.items():
        if secrets.compare_digest(x_api_key.encode(), key.encode()):
            return client_id

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing API key",
    )
