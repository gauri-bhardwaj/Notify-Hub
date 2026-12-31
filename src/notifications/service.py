from uuid import uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.database.models import Notification, Recipient
from src.database.repository import NotificationRepository, RecipientRepository
from src.notifications.idempotency import (
    IdempotencyConflictError,
    compute_request_hash,
)
from src.notifications.schemas import NotificationRequest, RecipientCreate


class RecipientAlreadyExistsError(Exception):
    """A recipient with this recipient_id is already registered."""


class NotificationService:
    def __init__(self, db: Session):
        self.repository = NotificationRepository(db)

    def create_notification(self, payload: NotificationRequest, client_id: str) -> Notification:
        request_hash = compute_request_hash(payload)

        existing = self.repository.get_by_idempotency_key(
            client_id, payload.idempotency_key
        )
        if existing is not None:
            if existing.request_hash != request_hash:
                raise IdempotencyConflictError()
            return existing

        notification = Notification(
            notification_id=f"ntf_{uuid4().hex[:12]}",
            client_id=client_id,
            recipient_id=payload.recipient_id,
            template_id=payload.template_id,
            channel=payload.channel.value,
            category=payload.category.value,
            idempotency_key=payload.idempotency_key,
            request_hash=request_hash,
            data=payload.data,
            status="QUEUED",
        )

        try:
            return self.repository.create(notification)
        except IntegrityError:
            self.repository.rollback()
            existing = self.repository.get_by_idempotency_key(
                client_id, payload.idempotency_key
            )
            if existing is None:
                raise
            if existing.request_hash != request_hash:
                raise IdempotencyConflictError()
            return existing

    def get_notification(self, notification_id: str) -> Notification | None:
        return self.repository.get_by_id(notification_id)


class RecipientService:
    def __init__(self, db: Session):
        self.repository = RecipientRepository(db)

    def create_recipient(self, payload: RecipientCreate) -> Recipient:
        recipient = Recipient(
            recipient_id=payload.recipient_id,
            entity_type=payload.entity_type.value,
            email=payload.email,
            phone=payload.phone,
        )
        try:
            return self.repository.create(recipient)
        except IntegrityError:
            self.repository.rollback()
            raise RecipientAlreadyExistsError()