import pytest
from jinja2 import UndefinedError

from src.notifications.channels.base import RenderedMessage
from src.notifications.rendering import (
    TemplateNotFoundError,
    render_notification,
)


def test_renders_body_and_subject():
    message = render_notification(
        "payment_received",
        "merchant@example.com",
        {
            "merchant_name": "Merchant One",
            "amount": 500,
            "currency": "INR",
            "transaction_id": "payment_123",
        },
    )

    assert message.recipient == "merchant@example.com"
    assert message.subject == "Payment received: 500 INR"
    assert "We've received a payment of 500 INR" in message.body
    assert "payment_123" in message.body


def test_missing_template_raises():
    with pytest.raises(TemplateNotFoundError):
        render_notification("does_not_exist", "x@example.com", {})


def test_strict_undefined_rejects_missing_data():
    with pytest.raises(UndefinedError):
        render_notification("payment_received", "x@example.com", {})


def test_all_shipped_templates_render_with_sample_data():
    samples = {
        "payment_received": {
            "merchant_name": "Merchant One",
            "amount": 500,
            "currency": "INR",
            "transaction_id": "payment_123",
        },
        "merchant_onboarded": {"merchant_name": "Merchant One"},
        "task_assigned": {
            "agent_name": "Agent One",
            "task_title": "Follow up on KYC",
            "priority": "high",
        },
    }
    for template_id, data in samples.items():
        message = render_notification(template_id, "x@example.com", data)
        assert message.body
        assert message.subject
