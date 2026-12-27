import pytest

from src.notifications.channels.email import EmailChannel
from src.notifications.channels.sms import SmsChannel
from src.notifications.factory import get_channel
from src.notifications.schemas import Channel


def test_get_email_channel():
    assert isinstance(get_channel(Channel.EMAIL), EmailChannel)


def test_get_sms_channel():
    assert isinstance(get_channel(Channel.SMS), SmsChannel)


def test_accepts_string_channel():
    assert isinstance(get_channel("email"), EmailChannel)


def test_unknown_channel_rejected():
    with pytest.raises(ValueError, match="Unsupported channel"):
        get_channel("fax")