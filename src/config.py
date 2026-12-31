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
SMTP_HOST = os.getenv("SMTP_HOST", "localhost")
SMTP_PORT = int(os.getenv("SMTP_PORT", "1025"))
SMTP_SENDER = os.getenv("SMTP_SENDER", "notifications@notifyhub.local")
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMS_PROVIDER_URL = os.getenv("SMS_PROVIDER_URL", "http://localhost:9000/sms")
