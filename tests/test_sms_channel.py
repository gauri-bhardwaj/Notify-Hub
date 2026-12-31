import socket
import threading

import pytest
import uvicorn

import src.notifications.channels.sms as sms_module
from src.notifications.channels.base import RenderedMessage
from src.notifications.channels.sms import SmsChannel, SmsDeliveryError
from simulators.sms_provider import app, clear_messages, get_messages


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture()
def provider_server(monkeypatch):
    clear_messages()
    config = uvicorn.Config(app, host="127.0.0.1", port=_free_port(), log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    monkeypatch.setattr(
        sms_module, "SMS_PROVIDER_URL", f"http://127.0.0.1:{config.port}/sms"
    )
    yield config.port
    server.should_exit = True
    thread.join(timeout=5)


def test_sms_channel_sends_to_provider(provider_server):
    message = RenderedMessage(recipient="+15550001", body="Payment received: 500 INR")

    result = SmsChannel().send(message)

    assert result.provider_message_id.startswith("mocksms_")
    recorded = get_messages()[0]
    assert recorded["to"] == "+15550001"
    assert "500 INR" in recorded["body"]


def test_sms_channel_raises_on_provider_error(provider_server):
    # Provider returns {"error": ...} without message_id for invalid payloads.
    message = RenderedMessage(recipient="", body="")

    with pytest.raises(SmsDeliveryError):
        SmsChannel().send(message)


def test_sms_channel_raises_when_provider_unreachable(monkeypatch):
    monkeypatch.setattr(sms_module, "SMS_PROVIDER_URL", "http://127.0.0.1:1/sms")
    message = RenderedMessage(recipient="+15550001", body="Hello")

    with pytest.raises(SmsDeliveryError, match="unreachable"):
        SmsChannel().send(message)
