import pytest
import socket

from src.notifications.channels.email import EmailChannel
from src.notifications.rendering import render_notification

aiosmtpd = pytest.importorskip("aiosmtpd.controller")

from aiosmtpd.controller import Controller


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_email_end_to_end_over_real_smtp(monkeypatch):
    received = []

    class Sink:
        async def handle_DATA(self, server, session, envelope):
            received.append(envelope)
            return "250 OK"

    controller = Controller(Sink(), hostname="127.0.0.1", port=_free_port())
    controller.start()
    try:
        monkeypatch.setattr("src.notifications.channels.email.SMTP_PORT", controller.port)
        message = render_notification(
            "payment_received",
            "merchant@example.com",
            {
                "merchant_name": "Acme",
                "amount": 500,
                "currency": "INR",
                "transaction_id": "payment_123",
            },
        )

        result = EmailChannel().send(message)

        assert result.provider_message_id.startswith("smtp-")
        envelope = received[0]
        assert envelope.rcpt_tos == ["merchant@example.com"]
        content = envelope.content.decode()
        assert "Subject: Payment received: 500 INR" in content
        assert "payment_123" in content
    finally:
        controller.stop()
