from sqlalchemy.orm import Session
from sqlalchemy import select

from src.database.models import Notification, Recipient


class NotificationRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, notification: Notification) -> Notification:
        self.db.add(notification)
        self.db.commit()
        self.db.refresh(notification)
        return notification

    def get_by_id(self, notification_id: str) -> Notification | None:
        return self.db.get(Notification, notification_id)

    def get_by_idempotency_key(self, client_id: str, idempotency_key: str) -> Notification | None:
        statement = select(Notification).where(
            Notification.client_id == client_id,
            Notification.idempotency_key == idempotency_key,
        )
        # run query and return first result or None
        return self.db.scalar(statement)

    # cancel failed db txn
    def rollback(self) -> None:
        self.db.rollback()

    def update_status(self, notification: Notification, status: str) -> Notification:
        notification.status = status
        self.db.commit()
        self.db.refresh(notification)
        return notification


class RecipientRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, recipient: Recipient) -> Recipient:
        self.db.add(recipient)
        self.db.commit()
        self.db.refresh(recipient)
        return recipient

    def get_by_id(self, recipient_id: str) -> Recipient | None:
        return self.db.get(Recipient, recipient_id)

    def rollback(self) -> None:
        self.db.rollback()
