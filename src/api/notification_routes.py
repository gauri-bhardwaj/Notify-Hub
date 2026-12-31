from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from src.auth.api_auth import get_client_id
from src.notifications.idempotency import IdempotencyConflictError

from src.database.connection import get_db
from src.notifications.schemas import (
    NotificationRequest,
    NotificationResponse,
    NotificationStatus,
    RecipientCreate,
    RecipientResponse,
)
from src.notifications.service import (
    NotificationService,
    RecipientAlreadyExistsError,
    RecipientService,
)
from src.workers.delivery_tasks import deliver_notification

router = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(get_client_id)],
)


@router.get("/notifications/{notification_id}", response_model=NotificationResponse)
def handle_notification_id(
    notification_id: str, db: Session = Depends(get_db)
) -> NotificationResponse:
    notification = NotificationService(db).get_notification(notification_id)
    if notification is None:
        raise HTTPException(status_code=404, detail="Notification not found")

    return NotificationResponse(
        notification_id=notification.notification_id,
        status=NotificationStatus(notification.status),
    )


@router.post("/notifications", status_code=202, response_model=NotificationResponse)
def handle_notification(
    payload: NotificationRequest,
    db: Session = Depends(get_db),
    client_id: str = Depends(get_client_id),
) -> NotificationResponse:
    try:
        notification = NotificationService(db).create_notification(payload, client_id)
    except IdempotencyConflictError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Idempotency key already used with a different request",
        )

    # Publish to the worker AFTER the DB commit. If this publish fails,
    # the notification stays QUEUED (dual-write gap) - a future transactional
    # outbox would close this; for now a queued scan can re-publish.
    queue = "transactional" if payload.category.value == "transactional" else "promotional"
    deliver_notification.apply_async(
        args=[notification.notification_id, notification.channel, notification.category],
        queue=queue,
    )

    return NotificationResponse(
        notification_id=notification.notification_id,
        status=NotificationStatus(notification.status),
    )


@router.post(
    "/recipients",
    status_code=status.HTTP_201_CREATED,
    response_model=RecipientResponse,
)
def handle_recipient(
    payload: RecipientCreate,
    db: Session = Depends(get_db),
) -> RecipientResponse:
    try:
        recipient = RecipientService(db).create_recipient(payload)
    except RecipientAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Recipient already exists",
        )

    return RecipientResponse(recipient_id=recipient.recipient_id)