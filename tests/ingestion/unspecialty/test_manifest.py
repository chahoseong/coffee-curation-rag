import json
from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from coffee_curation.ingestion.unspecialty import (
    ErrorCode,
    ManifestError,
    ResourceManifest,
    ResourceStatus,
    SnapshotManifest,
    SnapshotStatus,
)
from coffee_curation.ingestion.unspecialty.errors import ManifestValidationError

NOW = datetime(2026, 1, 1, 1, 2, 3, 123456, tzinfo=UTC)


@pytest.fixture
def snapshot() -> SnapshotManifest:
    catalog = ResourceManifest(
        url="https://example.org/catalog.json",
        path="catalog.json",
        collected_at=NOW,
        generated_at=NOW,
        http_status=200,
        content_type=None,
        size_bytes=0,
        sha256="a" * 64,
        etag=None,
        status=ResourceStatus.COMPLETED,
        error=None,
    )
    detail = replace(
        catalog, url="https://example.org/products/easy.json", path="products/easy.json"
    )
    return SnapshotManifest(
        1,
        uuid4(),
        "unspecialty",
        NOW,
        NOW,
        ("easy",),
        SnapshotStatus.COMPLETED,
        (catalog, detail),
        None,
    )


def test_round_trip_historical_scope(snapshot: SnapshotManifest) -> None:
    text = snapshot.to_json()
    data = json.loads(text)
    assert data["scope"] == ["easy"]
    assert data["snapshot_id"] == str(snapshot.snapshot_id)
    assert data["completed_at"] == "2026-01-01T01:02:03.123456Z"
    assert data["resources"][0]["etag"] is None
    assert data["resources"][0]["status"] == "completed"
    assert text.endswith("\n") and "\r" not in text
    assert SnapshotManifest.from_json(text) == snapshot


@pytest.mark.parametrize(
    "key,value",
    [
        ("schema_version", 2),
        ("schema_version", True),
        ("source", "other"),
        ("snapshot_id", "00000000-0000-0000-0000-000000000000"),
        ("started_at", "2027-01-01T00:00:00Z"),
        ("completed_at", "2026-01-01"),
        ("started_at", "2026-01-01T10:00:00+09:00"),
        ("status", "pending"),
        ("scope", ["easy", "easy"]),
        ("scope", ["../easy"]),
        ("scope", ["blend"]),
        ("scope", "easy"),
        ("scope", [1]),
        ("resources", []),
        ("resources", [None]),
        ("unexpected", "x"),
        ("error", "unexpected"),
    ],
)
def test_invalid_snapshot(snapshot: SnapshotManifest, key: str, value: object) -> None:
    data = json.loads(snapshot.to_json())
    data[key] = value
    with pytest.raises(ManifestValidationError):
        SnapshotManifest.from_json(json.dumps(data))


@pytest.mark.parametrize(
    "key,value",
    [
        ("path", "catalog.json"),
        ("path", "../file"),
        ("status", "failed"),
        ("status", "unknown"),
        ("generated_at", None),
        ("collected_at", "invalid"),
        ("url", None),
        ("http_status", 404),
        ("http_status", 200.0),
        ("etag", 123),
        ("size_bytes", -1),
        ("size_bytes", True),
        ("sha256", "a"),
        ("sha256", "x" * 64),
        ("error", "unexpected"),
        ("other", False),
    ],
)
def test_invalid_resource(snapshot: SnapshotManifest, key: str, value: object) -> None:
    data = json.loads(snapshot.to_json())
    data["resources"][1][key] = value
    with pytest.raises(ManifestValidationError):
        SnapshotManifest.from_json(json.dumps(data))


def test_missing_and_duplicate_keys(snapshot: SnapshotManifest) -> None:
    text = snapshot.to_json()
    for bad in (
        "{",
        "[]",
        text.replace("{", '{"source":"unspecialty",', 1),
        text.replace('"etag": null,', ""),
        text.replace('"schema_version": 1,', ""),
    ):
        with pytest.raises(ManifestValidationError):
            SnapshotManifest.from_json(bad)


def test_failure_sequence_and_nulls(snapshot: SnapshotManifest) -> None:
    failure = ResourceManifest(
        None,
        "catalog.json",
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        ResourceStatus.FAILED,
        ManifestError(ErrorCode.REQUEST_ERROR, "연결 실패"),
    )
    skipped = replace(
        failure,
        path="products/easy.json",
        status=ResourceStatus.NOT_ATTEMPTED,
        error=None,
    )
    failed = replace(
        snapshot,
        resources=(failure, skipped),
        status=SnapshotStatus.FAILED,
        error=ManifestError(ErrorCode.REQUEST_ERROR, "수집 실패"),
    )
    assert SnapshotManifest.from_json(failed.to_json()) == failed
    with pytest.raises(ManifestValidationError):
        replace(failure, error=None)
    with pytest.raises(ManifestValidationError):
        replace(failure, size_bytes=0)
    with pytest.raises(ManifestValidationError):
        replace(skipped, http_status=503)
    with pytest.raises(ManifestValidationError):
        replace(failed, error=None)
    with pytest.raises(ManifestValidationError):
        replace(failed, resources=(failure, snapshot.resources[1]))
    with pytest.raises(ManifestValidationError):
        replace(failed, resources=snapshot.resources)
    with pytest.raises(ManifestValidationError):
        replace(snapshot, resources=(failure, skipped))


@pytest.mark.parametrize("code", list(ErrorCode))
def test_structured_error(snapshot: SnapshotManifest, code: ErrorCode) -> None:
    error = ManifestError(code, "Failure.")
    detail = replace(
        snapshot.resources[1],
        status=ResourceStatus.FAILED,
        error=error,
        size_bytes=None,
        sha256=None,
    )
    failed = replace(
        snapshot,
        status=SnapshotStatus.FAILED,
        error=error,
        resources=(snapshot.resources[0], detail),
    )
    text = failed.to_json()
    assert json.loads(text)["error"] == {"code": code.value, "message": "Failure."}
    assert SnapshotManifest.from_json(text) == failed
    other = next(value for value in ErrorCode if value != code)
    with pytest.raises(ManifestValidationError):
        replace(failed, error=ManifestError(other, "Conflict."))
    for bad in (
        "old error",
        {"message": "missing code"},
        {"code": code},
        {"code": "bad", "message": "Failure."},
        {"code": code, "message": " "},
        {"code": code, "message": "Failure.", "extra": True},
    ):
        data = json.loads(text)
        data["error"] = bad
        data["resources"][1]["error"] = bad
        with pytest.raises(ManifestValidationError):
            SnapshotManifest.from_json(json.dumps(data))
