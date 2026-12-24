"""Notification request and response schemas."""
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Channel(StrEnum):
    EMAIL = "email"
    SMS = "sms"


class Category(StrEnum):
    TRANSACTIONAL = "transactional"
    PROMOTIONAL = "promotional"


class NotificationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recipient_id: str = Field(min_length=1, max_length=100)
    template_id: str = Field(min_length=1, max_length=100)
    channel: Channel
    category: Category
    idempotency_key: str = Field(min_length=1, max_length=128)
    data: dict[str, Any] = Field(default_factory=dict)