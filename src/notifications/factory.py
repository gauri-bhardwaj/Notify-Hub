from src.notifications.channels.base import NotificationChannel
from src.notifications.channels.email import EmailChannel
from src.notifications.channels.sms import SmsChannel
from src.notifications.schemas import Channel

_CHANNEL_CLASSES: dict[Channel, type[NotificationChannel]] = {
    Channel.EMAIL: EmailChannel,
    Channel.SMS: SmsChannel,
}


def get_channel(channel: Channel | str) -> NotificationChannel:
    try:
        channel_enum = Channel(channel)
        channel_class = _CHANNEL_CLASSES[channel_enum]
    except (ValueError, KeyError) as exc:
        raise ValueError(f"Unsupported channel: {channel!r}") from exc

    return channel_class()