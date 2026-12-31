from enum import StrEnum
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, model_validator

class Channel(StrEnum):
    EMAIL = "email"
    SMS = "sms"

class EntityType(StrEnum):
    MERCHANT = "merchant"
    AGENT = "agent"

class Category(StrEnum):
    TRANSACTIONAL = "transactional"
    PROMOTIONAL = "promotional"

class NotificationStatus(StrEnum):
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    RETRYING = "RETRYING"
    SENT = "SENT"
    DELIVERED = "DELIVERED"
    FAILED = "FAILED"
    DEAD_LETTERED = "DEAD_LETTERED"
    SUPPRESSED = "SUPPRESSED"

class NotificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient_id: str = Field(min_length=1, max_length=100)
    template_id: str = Field(min_length=1, max_length=100)
    channel: Channel
    category: Category
    idempotency_key: str = Field(min_length=1, max_length=128)
    data: dict[str, Any] = Field(default_factory=dict)

class NotificationResponse(BaseModel):
    notification_id: str
    status: NotificationStatus


class RecipientCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient_id: str = Field(min_length=1, max_length=100)
    entity_type: EntityType
    email: str | None = Field(default=None, min_length=3, max_length=254)
    phone: str | None = Field(default=None, min_length=1, max_length=32)

    @model_validator(mode="after")
    def require_contact(self) -> "RecipientCreate":
        if not self.email and not self.phone:
            raise ValueError("At least one of email or phone is required")
        return self


class RecipientResponse(BaseModel):
    recipient_id: str
