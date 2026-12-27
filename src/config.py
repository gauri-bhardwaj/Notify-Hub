import os

from dotenv import load_dotenv

load_dotenv()

def _parse_api_keys(raw: str) -> dict[str, str]:
    if not raw.strip():
        raise ValueError("API_KEYS must not be empty")

    result: dict[str, str] = {}
    for item in raw.split(","):
        client_id, separator, key = item.strip().partition(":")
        if not separator or not client_id or not key:
            raise ValueError("API_KEYS must contain client_id:key pairs")
        result[key] = client_id

    return result

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./notifyhub.db")
API_KEY_TO_CLIENT = _parse_api_keys(
    os.getenv(
        "API_KEYS",
        "payment_client:dev-payment-key,merchant_client:dev-merchant-key",
    )
)
