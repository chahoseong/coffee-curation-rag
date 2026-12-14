from datetime import UTC, datetime
from pathlib import Path
from typing import Final
from uuid import UUID

import httpx2

from .collector import UnspecialtyCollector
from .errors import (
    CollectionConnectionError,
    CollectionError,
    CollectionHTTPError,
    CollectionTimeoutError,
    EndpointDiscoveryError,
    RawDataRepositoryError,
)
from .manifest import (
    SOURCE,
    ErrorCode,
    ManifestError,
    ResourceManifest,
    ResourceStatus,
    SnapshotManifest,
    SnapshotStatus,
    expected_resource_paths,
)
from .repository import UnspecialtyRawDataRepository
from .resource import CollectedResource, FailedResource

_CATEGORIES: Final[tuple[str, ...]] = ("blend",)


def _create_client() -> httpx2.Client:
    return httpx2.Client()


def _collection_error(exc: CollectionError) -> ManifestError:
    # Never serialize transport errors, response bodies or untrusted catalog URLs.
    if isinstance(exc, CollectionTimeoutError):
        return ManifestError(ErrorCode.REQUEST_ERROR, "Request timed out.")
    if isinstance(exc, CollectionConnectionError):
        return ManifestError(ErrorCode.REQUEST_ERROR, "Request failed.")
    if isinstance(exc, CollectionHTTPError):
        return ManifestError(
            ErrorCode.HTTP_ERROR, f"HTTP request returned {exc.resource.status_code}."
        )
    if isinstance(exc, EndpointDiscoveryError):
        return ManifestError(
            ErrorCode.DISCOVERY_ERROR, "No permitted category endpoint found."
        )
    return ManifestError(
        ErrorCode.INVALID_RESPONSE, "Invalid JSON or response metadata."
    )


def _unsaved(
    path: str,
    resource: FailedResource | CollectedResource | None = None,
    error: ManifestError | None = None,
) -> ResourceManifest:
    return ResourceManifest(
        path=path,
        url=resource.request_url if resource else None,
        collected_at=resource.received_at if resource else None,
        generated_at=resource.generated_at if resource else None,
        http_status=resource.status_code if resource else None,
        content_type=resource.content_type if resource else None,
        etag=resource.etag if resource else None,
        size_bytes=None,
        sha256=None,
        status=ResourceStatus.FAILED if error else ResourceStatus.NOT_ATTEMPTED,
        error=error,
    )


class UnspecialtyCollectionPipeline:
    """Run one collection and return its manifest only after publication."""

    def __init__(self, data_dir: Path) -> None:
        self._repository = UnspecialtyRawDataRepository(root=data_dir)

    def _collect(
        self, snapshot_id: UUID, scope: tuple[str, ...]
    ) -> tuple[ResourceManifest, ...]:
        paths = expected_resource_paths(scope)
        entries: list[ResourceManifest] = []
        with _create_client() as client:
            results = UnspecialtyCollector(client).collect(scope)
            for path in paths:
                try:
                    resource = next(results, None)
                except CollectionError as exc:
                    entries.append(_unsaved(path, exc.resource, _collection_error(exc)))
                    break
                if resource is None or resource.name != path:
                    error = ManifestError(
                        ErrorCode.INVALID_RESPONSE,
                        "Expected resource was not returned.",
                    )
                    entries.append(_unsaved(path, error=error))
                    break
                try:
                    entries.append(
                        self._repository.save_resource(snapshot_id, resource)
                    )
                except RawDataRepositoryError:
                    error = ManifestError(
                        ErrorCode.STORAGE_ERROR, "Could not save resource."
                    )
                    entries.append(_unsaved(path, resource, error))
                    break

        entries.extend(_unsaved(path) for path in paths[len(entries) :])
        return tuple(entries)

    def run(self) -> SnapshotManifest:
        started_at = datetime.now(UTC)
        scope = tuple(dict.fromkeys(_CATEGORIES))
        snapshot_id = self._repository.create_snapshot()
        resources = self._collect(snapshot_id, scope)
        failure = next(
            (r for r in resources if r.status is ResourceStatus.FAILED), None
        )
        error = None
        if failure and failure.error:
            error = ManifestError(
                failure.error.code, f"Collection failed at {failure.path}."
            )
        manifest = SnapshotManifest(
            schema_version=1,
            snapshot_id=snapshot_id,
            source=SOURCE,
            started_at=started_at,
            completed_at=datetime.now(UTC),
            scope=scope,
            status=SnapshotStatus.FAILED if failure else SnapshotStatus.COMPLETED,
            resources=resources,
            error=error,
        )
        # Finalization errors must escape; never attempt a second publication.
        self._repository.finalize_snapshot(manifest)
        return manifest
