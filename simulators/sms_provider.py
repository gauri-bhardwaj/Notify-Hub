"""Mock SMS provider: a tiny FastAPI app that records messages in memory.

Run standalone:
    uvicorn simulators.sms_provider:app --port 9000
"""

from fastapi import FastAPI

app = FastAPI(title="Mock SMS Provider")

_messages: list[dict] = []


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/sms")
async def send_sms(payload: dict) -> dict:
    to = payload.get("to")
    body = payload.get("body")
    if not to or not body:
        return {"error": "to and body are required"}

    message_id = f"mocksms_{len(_messages) + 1:08d}"
    _messages.append({"message_id": message_id, "to": to, "body": body})
    return {"message_id": message_id, "status": "accepted"}


def get_messages() -> list[dict]:
    return list(_messages)


def clear_messages() -> None:
    _messages.clear()
