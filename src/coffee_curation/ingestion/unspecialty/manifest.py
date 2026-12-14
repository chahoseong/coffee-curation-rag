import json
import re
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Self
from uuid import UUID

from .errors import InvalidPathError, ManifestValidationError

SOURCE = "unspecialty"
_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_RESERVED = re.compile(r"con|prn|aux|nul|(?:com|lpt)[0-9]")


class SnapshotStatus(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"


class ResourceStatus(StrEnum):
    COMPLETED = "completed"
    FAILED = "failed"
    NOT_ATTEMPTED = "not_attempted"


def _valid_slug(slug: str) -> bool:
    return bool(
        isinstance(slug, str)
        and _SLUG.fullmatch(slug)
        and not _RESERVED.fullmatch(slug)
    )


def validate_resource_path(path: str) -> None:
    if path == "catalog.json":
        return
    match = (
        re.fullmatch(r"products/([^/]+)\.json", path) if isinstance(path, str) else None
    )
    if not match or not _valid_slug(match[1]):
        raise InvalidPathError("Invalid Unspecialty resource path.")


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ManifestValidationError(message)


def _check_time(value: datetime) -> None:
    _require(
        isinstance(value, datetime) and value.utcoffset() == timedelta(0),
        "Expected a UTC timestamp.",
    )


def _parse_time(value: object) -> datetime:
    if not isinstance(value, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]{1,6})?Z",
        value,
    ):
        raise ManifestValidationError("Expected an ISO 8601 UTC timestamp.")
    return datetime.fromisoformat(value)


class ErrorCode(StrEnum):
    REQUEST_ERROR = "request_error"
    HTTP_ERROR = "http_error"
    INVALID_RESPONSE = "invalid_response"
    DISCOVERY_ERROR = "discovery_error"
    STORAGE_ERROR = "storage_error"


@dataclass(frozen=True, slots=True)
class ManifestError:
    code: ErrorCode
    message: str

    def __post_init__(self) -> None:
        _require(isinstance(self.code, ErrorCode), "Invalid error code.")
        _require(
            isinstance(self.message, str) and bool(self.message.strip()),
            "Invalid error message.",
        )


def _parse_error(value: object) -> ManifestError | None:
    if value is None:
        return None
    if not isinstance(value, dict) or value.keys() != {"code", "message"}:
        raise ManifestValidationError("Invalid error fields.")
    return ManifestError(ErrorCode(value["code"]), value["message"])


def expected_resource_paths(scope: tuple[str, ...]) -> tuple[str, ...]:
    return ("catalog.json", *(f"products/{slug}.json" for slug in scope))


def _check_error(error: ManifestError | None, failed: bool) -> None:
    if failed:
        _require(isinstance(error, ManifestError), "Missing failure reason.")
    else:
        _require(error is None, "Unexpected failure reason.")


@dataclass(frozen=True, slots=True)
class ResourceManifest:
    url: str | None
    path: str
    collected_at: datetime | None
    generated_at: datetime | None
    http_status: int | None
    content_type: str | None
    size_bytes: int | None
    sha256: str | None
    etag: str | None
    status: ResourceStatus
    error: ManifestError | None

    def __post_init__(self) -> None:
        try:
            validate_resource_path(self.path)
        except InvalidPathError:
            raise ManifestValidationError("Invalid resource path.") from None
        _require(isinstance(self.status, ResourceStatus), "Invalid resource status.")
        _check_error(self.error, self.status is ResourceStatus.FAILED)
        for text in (self.url, self.content_type, self.etag):
            _require(
                text is None or isinstance(text, str), "Invalid resource metadata."
            )
        for timestamp in (self.collected_at, self.generated_at):
            if timestamp is not None:
                _check_time(timestamp)
        if self.http_status is not None:
            _require(
                type(self.http_status) is int and 100 <= self.http_status <= 599,
                "Invalid HTTP status.",
            )
        if self.status is ResourceStatus.COMPLETED:
            _require(
                bool(self.url and self.url.strip())
                and self.collected_at is not None
                and self.generated_at is not None,
                "Missing collection metadata.",
            )
            _require(
                self.http_status is not None and 200 <= self.http_status < 300,
                "Expected successful HTTP status.",
            )
            _require(
                type(self.size_bytes) is int and self.size_bytes >= 0,
                "Invalid file size.",
            )
            _require(
                isinstance(self.sha256, str)
                and re.fullmatch(r"[0-9a-f]{64}", self.sha256) is not None,
                "Invalid SHA-256.",
            )
        else:
            _require(
                self.size_bytes is None and self.sha256 is None,
                "Unexpected file metadata.",
            )
        if self.status is ResourceStatus.NOT_ATTEMPTED:
            _require(
                all(
                    v is None
                    for v in (
                        self.collected_at,
                        self.generated_at,
                        self.http_status,
                        self.content_type,
                        self.etag,
                    )
                ),
                "Unexpected response metadata.",
            )


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    _require(len(result) == len(pairs), "Duplicate JSON key.")
    return result


def _encode(value: object) -> str:
    if isinstance(value, datetime):
        return value.isoformat().removesuffix("+00:00") + "Z"
    if isinstance(value, UUID):
        return str(value)
    raise TypeError("Unsupported manifest value.")


@dataclass(frozen=True, slots=True)
class SnapshotManifest:
    schema_version: int
    snapshot_id: UUID
    source: str
    started_at: datetime
    completed_at: datetime
    scope: tuple[str, ...]
    status: SnapshotStatus
    resources: tuple[ResourceManifest, ...]
    error: ManifestError | None

    def __post_init__(self) -> None:
        _require(
            type(self.schema_version) is int and self.schema_version == 1,
            "Unsupported schema version.",
        )
        _require(
            isinstance(self.snapshot_id, UUID) and self.snapshot_id.version == 4,
            "Expected UUID v4.",
        )
        _require(self.source == SOURCE, "Invalid source.")
        _check_time(self.started_at)
        _check_time(self.completed_at)
        _require(self.started_at <= self.completed_at, "Invalid snapshot time range.")
        _require(isinstance(self.status, SnapshotStatus), "Invalid snapshot status.")
        _check_error(self.error, self.status is SnapshotStatus.FAILED)
        _require(
            isinstance(self.scope, tuple)
            and all(_valid_slug(s) for s in self.scope)
            and len(set(self.scope)) == len(self.scope),
            "Invalid scope.",
        )
        _require(
            isinstance(self.resources, tuple)
            and all(isinstance(r, ResourceManifest) for r in self.resources),
            "Invalid resources.",
        )
        # Validate historical snapshots against their own scope, not today's policy.
        expected = expected_resource_paths(self.scope)
        _require(
            tuple(r.path for r in self.resources) == expected,
            "Resources do not match scope order.",
        )
        failed = False
        for resource in self.resources:
            if failed:
                _require(
                    resource.status is ResourceStatus.NOT_ATTEMPTED,
                    "Resource after failure.",
                )
            elif resource.status is ResourceStatus.FAILED:
                _require(
                    self.error is not None
                    and resource.error is not None
                    and self.error.code == resource.error.code,
                    "Inconsistent error codes.",
                )
                failed = True
            else:
                _require(
                    resource.status is ResourceStatus.COMPLETED,
                    "Unexpected unattempted resource.",
                )
        _require(
            failed == (self.status is SnapshotStatus.FAILED),
            "Inconsistent snapshot status.",
        )

    def to_json(self) -> str:
        return (
            json.dumps(asdict(self), default=_encode, ensure_ascii=False, indent=2)
            + "\n"
        )

    @classmethod
    def from_json(cls, content: str) -> Self:
        try:
            data = json.loads(content, object_pairs_hook=_unique_keys)
            if not isinstance(data, dict) or data.keys() != {
                f.name for f in fields(cls)
            }:
                raise ManifestValidationError("Invalid snapshot fields.")
            if not isinstance(data["scope"], list) or not isinstance(
                data["resources"], list
            ):
                raise ManifestValidationError("Expected scope and resource arrays.")
            resources = []
            for item in data["resources"]:
                if not isinstance(item, dict) or item.keys() != {
                    f.name for f in fields(ResourceManifest)
                }:
                    raise ManifestValidationError("Invalid resource fields.")
                for key in ("collected_at", "generated_at"):
                    if item[key] is not None:
                        item[key] = _parse_time(item[key])
                item["error"] = _parse_error(item["error"])
                item["status"] = ResourceStatus(item["status"])
                resources.append(ResourceManifest(**item))
            identifier = UUID(str(data["snapshot_id"]))
            _require(str(identifier) == data["snapshot_id"], "Invalid snapshot ID.")
            return cls(
                schema_version=data["schema_version"],
                snapshot_id=identifier,
                source=data["source"],
                started_at=_parse_time(data["started_at"]),
                completed_at=_parse_time(data["completed_at"]),
                scope=tuple(data["scope"]),
                status=SnapshotStatus(data["status"]),
                resources=tuple(resources),
                error=_parse_error(data["error"]),
            )
        except ManifestValidationError:
            raise
        except (ValueError, TypeError, RecursionError):
            raise ManifestValidationError("Invalid snapshot JSON.") from None
