"""Delivery task: the async worker half of NotifyHub.

Flow: load notification -> resolve recipient contact -> render template
-> send via channel factory -> update status. Raises on failure so Celery
retries with backoff; exhausted retries mark the notification DEAD_LETTERED.
"""

from sqlalchemy.orm import Session

from src.database.connection import SessionLocal
from src.database.repository import NotificationRepository, RecipientRepository
from src.notifications.channels.base import NotificationChannel
from src.notifications.factory import get_channel
from src.notifications.rendering import TemplateNotFoundError, render_notification
from src.notifications.schemas import Channel
from src.workers.celery_app import celery_app

RETRY_BACKOFF_SECONDS = 2
RETRY_BACKOFF_FACTOR = 4
MAX_RETRIES = 5

# Statuses a delivery attempt may legitimately move a notification out of.
_ACTIVE_STATUSES = {"QUEUED", "PROCESSING", "RETRYING"}


class PermanentDeliveryError(Exception):
    """Failure that retrying cannot fix (bad template, missing contact)."""


def _resolve_contact(recipient, channel: Channel) -> str:
    contact = recipient.email if channel == Channel.EMAIL else recipient.phone
    if not contact:
        raise PermanentDeliveryError(
            f"Recipient {recipient.recipient_id} has no {channel.value} contact"
        )
    return contact


def _is_stale(notification) -> bool:
    return notification.status not in _ACTIVE_STATUSES


@celery_app.task(
    bind=True,
    name="tasks.deliver_notification",
    autoretry_for=(Exception,),
    retry_backoff=RETRY_BACKOFF_SECONDS,
    retry_backoff_factor=RETRY_BACKOFF_FACTOR,
    retry_jitter=True,
    max_retries=MAX_RETRIES,
)
def deliver_notification(self, notification_id: str, channel: str, category: str):
    db: Session = SessionLocal()
    try:
        repository = NotificationRepository(db)
        notification = repository.get_by_id(notification_id)
        if notification is None:
            # Notification vanished (e.g. test data); nothing to retry.
            return {"notification_id": notification_id, "skipped": "not_found"}

        if _is_stale(notification):
            # A previous attempt already finished this notification
            # (redelivery after ack loss). Never regress its status.
            return {
                "notification_id": notification_id,
                "skipped": f"already_{notification.status.lower()}",
            }

        channel_enum = Channel(channel)
        recipient = RecipientRepository(db).get_by_id(notification.recipient_id)
        if recipient is None:
            raise PermanentDeliveryError(
                f"Unknown recipient {notification.recipient_id}"
            )

        repository.update_status(notification, "RETRYING" if self.request.retries else "PROCESSING")

        try:
            message = render_notification(
                notification.template_id,
                _resolve_contact(recipient, channel_enum),
                notification.data,
            )
        except TemplateNotFoundError as exc:
            raise PermanentDeliveryError(f"Unknown template: {exc}") from exc

        sender: NotificationChannel = get_channel(channel_enum)
        result = sender.send(message)

        notification = repository.get_by_id(notification_id)
        repository.update_status(notification, "SENT")
        return {
            "notification_id": notification_id,
            "provider_message_id": result.provider_message_id,
        }
    except PermanentDeliveryError:
        notification = repository.get_by_id(notification_id)
        if notification is not None:
            repository.update_status(notification, "FAILED")
        return {"notification_id": notification_id, "skipped": "permanent_error"}
    except Exception:
        if self.request.retries >= MAX_RETRIES:
            notification = repository.get_by_id(notification_id)
            if notification is not None and not _is_stale(notification):
                repository.update_status(notification, "DEAD_LETTERED")
        raise
    finally:
        db.close()
