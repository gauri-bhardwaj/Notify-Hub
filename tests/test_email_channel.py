from email.message import EmailMessage

import pytest

import src.notifications.channels.email as email_module
from src.notifications.channels.base import RenderedMessage
from src.notifications.channels.email import EmailChannel


class FakeSmtp:
    def __init__(self, host, port, timeout=None):
        assert host and port
        self.sent: list[EmailMessage] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def send_message(self, email):
        self.sent.append(email)


@pytest.fixture()
def fake_smtp(monkeypatch):
    instance = FakeSmtp.__new__(FakeSmtp)
    instance.sent = []
    monkeypatch.setattr(email_module.smtplib, "SMTP", lambda *args, **kwargs: instance)
    return instance


def test_email_send_builds_message_and_returns_provider_id(fake_smtp):
    message = RenderedMessage(
        recipient="merchant@example.com",
        subject="Payment received",
        body="Hello",
    )

    result = EmailChannel().send(message)

    assert result.provider_message_id.startswith("smtp-")
    sent = fake_smtp.sent[0]
    assert sent["To"] == "merchant@example.com"
    assert sent["Subject"] == "Payment received"
    assert "Hello" in sent.get_content()


def test_email_send_uses_default_subject(fake_smtp):
    message = RenderedMessage(recipient="merchant@example.com", body="Hello")

    EmailChannel().send(message)

    assert fake_smtp.sent[0]["Subject"] == "(no subject)"
