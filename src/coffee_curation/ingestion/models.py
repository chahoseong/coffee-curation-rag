"""Source-neutral collection events and versioned storage records."""

from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    model_validator,
)

type SourceKey = Annotated[str, Field(pattern=r"^[a-z0-9-]+/[a-z0-9-]+$")]
type Status = Literal["complete", "partial", "failed"]
type State = Literal["succeeded", "failed", "excluded", "interrupted"]
type Representation = Literal["http-body", "tool-result", "rendered-dom"]


def now() -> datetime:
    return datetime.now(UTC)


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Scope(Record):
    mode: Literal["sample", "source"]
    limit: int | None = Field(default=None, gt=0)
    features: list[str] = []
    range: str

    @model_validator(mode="after")
    def consistent(self) -> Self:
        if (self.limit is not None) != (self.mode == "sample"):
            raise ValueError("invalid sample scope")
        return self


class Discovery(Record):
    closed: bool
    basis: str
    reported: int | None = Field(default=None, ge=0)
    observed: int = Field(default=0, ge=0)


class Attempt(Record):
    n: int = Field(ge=1)
    at: AwareDatetime
    result: str
    wait_ms: int = Field(default=0, ge=0)


class Task(Record):
    key: str
    role: str
    parents: list[str] = []
    ref: str
    status: State
    artifact_id: str | None = None
    reason: str | None = None
    attempts: list[Attempt] = []


class Artifact(Record):
    id: str = Field(pattern=r"^\d{6,}$")
    path: str
    representation: Representation
    access: str
    received_at: AwareDatetime
    generated_at: AwareDatetime | None = None
    media_type: str
    size_bytes: int = Field(ge=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    origin: dict[str, JsonValue]


def totals(tasks: list[Task]) -> dict[str, int]:
    counts = Counter(t.status for t in tasks)
    return {s: counts[s] for s in ("succeeded", "failed", "excluded", "interrupted")}


def outcome(tasks: list[Task], discovery: Discovery, issues: list[str]) -> Status:
    if not any(not t.parents and t.status == "succeeded" for t in tasks):
        return "failed"
    if (
        issues
        or not discovery.closed
        or any(t.status in ("failed", "interrupted") for t in tasks)
    ):
        return "partial"
    return "complete"


class Manifest(Record):
    manifest_version: Literal[1] = 1
    snapshot_id: UUID
    run_id: UUID
    source: SourceKey
    collector_version: str
    scope: Scope
    # Preserve the v1 wire format and honor deadlines on existing snapshots.
    policy_ref: str
    retain_until: AwareDatetime | None
    started_at: AwareDatetime
    finished_at: AwareDatetime
    status: Status
    discovery: Discovery
    counts: dict[str, int]
    issues: list[str]
    tasks: list[Task]
    artifacts: list[Artifact]

    @model_validator(mode="after")
    def references(self) -> Self:
        if self.counts != totals(self.tasks) or self.status != outcome(
            self.tasks, self.discovery, self.issues
        ):
            raise ValueError("inconsistent outcome")
        if self.discovery.closed and self.discovery.reported not in (
            None,
            self.discovery.observed,
        ):
            raise ValueError("inconsistent discovery")
        if self.finished_at < self.started_at:
            raise ValueError("invalid time range")
        seen: set[str] = set()
        refs: set[str] = set()
        for task in self.tasks:
            if task.key in seen or not seen.issuperset(task.parents):
                raise ValueError("invalid task reference")
            seen.add(task.key)
            if task.status == "succeeded" and not task.artifact_id:
                raise ValueError("missing successful artifact")
            if task.status != "succeeded" and not task.reason:
                raise ValueError("missing reason")
            if task.artifact_id is not None:
                if task.artifact_id in refs or task.status not in (
                    "succeeded",
                    "failed",
                ):
                    raise ValueError("invalid artifact reference")
                refs.add(task.artifact_id)
        for a in self.artifacts:
            if a.path != f"artifacts/{a.id}.bin" or a.id not in refs:
                raise ValueError("invalid artifact path or reference")
            refs.remove(a.id)
        if refs:
            raise ValueError("missing artifact")
        return self


@dataclass(frozen=True)
class Discovered:
    key: str
    role: str
    ref: str
    parents: tuple[str, ...] = ()


@dataclass
class Payload:
    body: bytes
    media_type: str
    origin: dict[str, JsonValue]
    attempts: list[Attempt] = field(default_factory=list)
    representation: Representation = "http-body"
    access: str = "http"
    received_at: datetime = field(default_factory=now)
    generated_at: datetime | None = None


@dataclass(frozen=True)
class Captured:
    key: str
    payload: Payload
    problem: str | None = None


@dataclass(frozen=True)
class Failed:
    key: str
    reason: str
    attempts: list[Attempt] = field(default_factory=list)


@dataclass(frozen=True)
class Excluded:
    key: str
    reason: str


@dataclass(frozen=True)
class Finished:
    discovery: Discovery
    issues: tuple[str, ...] = ()


type Event = Discovered | Captured | Failed | Excluded | Finished
