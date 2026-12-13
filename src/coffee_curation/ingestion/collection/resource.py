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
