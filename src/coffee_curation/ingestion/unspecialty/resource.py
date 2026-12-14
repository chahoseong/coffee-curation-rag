from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True, slots=True)
class CollectedResource:
    name: str
    content: bytes = field(repr=False)
    request_url: str
    received_at: datetime
    generated_at: datetime
    status_code: int
    content_type: str | None
    etag: str | None


@dataclass(frozen=True, slots=True)
class FailedResource:
    """Known metadata only; never carry the response body on failure."""

    name: str
    request_url: str | None = None
    received_at: datetime | None = None
    generated_at: datetime | None = None
    status_code: int | None = None
    content_type: str | None = None
    etag: str | None = None
