import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class ChatUploadRequest(BaseModel):
    # ~100k chars covers months of a WhatsApp chat; analysis uses the latest turns.
    raw_text: str = Field(min_length=1, max_length=100_000)
    thread_label: str | None = Field(default=None, max_length=255)


class RedactedTurn(BaseModel):
    speaker: str
    text: str


class ChatUploadResponse(BaseModel):
    id: uuid.UUID
    thread_id: uuid.UUID
    turns: list[RedactedTurn]
    expires_at: datetime
