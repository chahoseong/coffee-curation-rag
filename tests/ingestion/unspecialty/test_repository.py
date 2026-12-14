import json
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid4

import httpx2
import pytest

from coffee_curation.ingestion.unspecialty import (
    CollectedResource,
    ErrorCode,
    ManifestError,
    ResourceManifest,
    ResourceStatus,
    SnapshotManifest,
    SnapshotStatus,
    UnspecialtyCollector,
    UnspecialtyRawDataRepository,
)
from coffee_curation.ingestion.unspecialty import repository as storage
from coffee_curation.ingestion.unspecialty.errors import (
    CollectionHTTPError,
    InvalidPathError,
    ManifestValidationError,
    ResourceAlreadyExistsError,
    ResourceIntegrityError,
    ResourceNotFoundError,
    SnapshotAlreadyExistsError,
    SnapshotFinalizationError,
    SnapshotNotFoundError,
    StorageError,
)

NOW = datetime(2026, 1, 1, tzinfo=UTC)
BODY = '{ "name": "테스트 원두" }\r\n'.encode()
CATALOG = "catalog.json"
DETAIL = "products/blend.json"


@pytest.fixture
def repo(tmp_path: Path) -> UnspecialtyRawDataRepository:
    return UnspecialtyRawDataRepository(tmp_path / "raw")


def folder(tmp_path: Path, identifier: UUID, *, staging: bool = False) -> Path:
    area = ".staging" if staging else "snapshots"
    return tmp_path / "raw" / "unspecialty" / area / str(identifier)


def resource(name: str) -> CollectedResource:
    return CollectedResource(
        name,
        BODY,
        "https://example.org/" + name,
        NOW,
        NOW,
        200,
        "application/json",
        '"test"',
    )


def snapshot(
    identifier: UUID, *entries: ResourceManifest, failed: bool = False
) -> SnapshotManifest:
    return SnapshotManifest(
        1,
        identifier,
        "unspecialty",
        NOW,
        NOW,
        ("blend",),
        SnapshotStatus.FAILED if failed else SnapshotStatus.COMPLETED,
        entries,
        ManifestError(ErrorCode.REQUEST_ERROR, "Collection failed.")
        if failed
        else None,
    )


def missing(name: str, *, skipped: bool = False) -> ResourceManifest:
    return ResourceManifest(
        None,
        name,
        None,
        None,
        None,
        None,
        None,
        None,
        None,
        ResourceStatus.NOT_ATTEMPTED if skipped else ResourceStatus.FAILED,
        None if skipped else ManifestError(ErrorCode.REQUEST_ERROR, "Unavailable."),
    )


def stage(repo: UnspecialtyRawDataRepository) -> SnapshotManifest:
    identifier = repo.create_snapshot()
    return snapshot(
        identifier,
        *(repo.save_resource(identifier, resource(name)) for name in (CATALOG, DETAIL)),
    )


def test_publish_and_read(repo: UnspecialtyRawDataRepository, tmp_path: Path) -> None:
    assert repo.list_snapshots() == []
    manifest = stage(repo)
    identifier = manifest.snapshot_id
    assert identifier.version == 4
    staging = folder(tmp_path, identifier, staging=True)
    assert (staging / DETAIL).read_bytes() == BODY
    assert repo.list_snapshots() == []
    with pytest.raises(SnapshotNotFoundError):
        repo.read_manifest(identifier)
    entry = manifest.resources[1]
    assert entry.size_bytes == len(BODY)
    assert entry.sha256 == sha256(BODY).hexdigest()
    assert entry.etag == '"test"'
    assert entry.url == resource(DETAIL).request_url
    assert entry.collected_at == entry.generated_at == NOW
    assert entry.http_status == 200
    assert entry.content_type == "application/json"
    repo.finalize_snapshot(manifest)
    assert not staging.exists()
    final = folder(tmp_path, identifier)
    assert (final / "manifest.json").read_bytes() == manifest.to_json().encode()
    assert repo.list_snapshots() == [manifest]
    assert repo.read_manifest(identifier) == manifest
    assert repo.read_resource(identifier, DETAIL) == BODY
    with pytest.raises(ResourceNotFoundError):
        repo.read_resource(identifier, "products/other.json")
    with pytest.raises(SnapshotNotFoundError):
        repo.save_resource(identifier, resource(DETAIL))


def test_filter_and_sort(repo: UnspecialtyRawDataRepository) -> None:
    completed = stage(repo)
    failed = snapshot(
        repo.create_snapshot(),
        missing(CATALOG),
        missing(DETAIL, skipped=True),
        failed=True,
    )
    failed = replace(
        failed,
        started_at=NOW + timedelta(hours=1),
        completed_at=NOW + timedelta(hours=2),
    )
    repo.finalize_snapshot(failed)
    repo.finalize_snapshot(completed)
    assert repo.list_snapshots() == [failed, completed]
    assert repo.list_snapshots(status=SnapshotStatus.FAILED) == [failed]
    assert repo.list_snapshots(status=SnapshotStatus.COMPLETED) == [completed]
    for name in (CATALOG, DETAIL):
        with pytest.raises(ResourceNotFoundError):
            repo.read_resource(failed.snapshot_id, name)
    with pytest.raises(SnapshotNotFoundError):
        repo.read_resource(uuid4(), CATALOG)


@pytest.mark.parametrize("status", [200, 503])
def test_collect_and_store(repo: UnspecialtyRawDataRepository, status: int) -> None:
    base = "https://api.unspecialty.com/ai/"
    data = {"generatedAt": "2025-12-31T23:00:00Z"}
    catalog = json.dumps(
        {
            **data,
            "sources": [{"categories": [{"slug": "blend", "file": base + DETAIL}]}],
        }
    ).encode()
    detail = json.dumps({**data, "products": []}).encode()

    def respond(request: httpx2.Request) -> httpx2.Response:
        if str(request.url) == base + CATALOG:
            return httpx2.Response(200, content=catalog)
        assert str(request.url) == base + DETAIL
        return httpx2.Response(status, content=detail)

    identifier = repo.create_snapshot()
    with httpx2.Client(transport=httpx2.MockTransport(respond)) as client:
        collector = UnspecialtyCollector(client)
        results = collector.collect(("blend",))
        first = repo.save_resource(identifier, next(results))
        if status == 503:
            with pytest.raises(CollectionHTTPError):
                next(results)
            second = missing(DETAIL)
        else:
            second = repo.save_resource(identifier, next(results))
        manifest = replace(
            snapshot(identifier, first, second, failed=status == 503),
            scope=("blend",),
        )
        repo.finalize_snapshot(manifest)
    assert repo.read_manifest(identifier).scope == ("blend",)
    assert repo.read_resource(identifier, CATALOG) == catalog
    if status == 200:
        assert repo.read_resource(identifier, DETAIL) == detail
    else:
        with pytest.raises(ResourceNotFoundError):
            repo.read_resource(identifier, DETAIL)


@pytest.mark.parametrize("published", [False, True])
@pytest.mark.parametrize("content", [None, b"small", b"x" * len(BODY)])
def test_integrity(
    repo: UnspecialtyRawDataRepository,
    tmp_path: Path,
    published: bool,
    content: bytes | None,
) -> None:
    manifest = stage(repo)
    identifier = manifest.snapshot_id
    if published:
        repo.finalize_snapshot(manifest)
    path = folder(tmp_path, identifier, staging=not published) / DETAIL
    if content is None:
        path.unlink()
    else:
        path.write_bytes(content)
    with pytest.raises(ResourceIntegrityError):
        if published:
            repo.read_resource(identifier, DETAIL)
        else:
            repo.finalize_snapshot(manifest)
    assert bool(repo.list_snapshots()) == published


def test_unregistered_file(repo: UnspecialtyRawDataRepository) -> None:
    manifest = stage(repo)
    repo.save_resource(manifest.snapshot_id, resource("products/extra.json"))
    with pytest.raises(ResourceIntegrityError):
        repo.finalize_snapshot(manifest)
    assert not repo.list_snapshots()


@pytest.mark.parametrize("bad", [b"{", b"\xff", None, b"wrong-id"])
def test_corrupt_manifest(
    repo: UnspecialtyRawDataRepository, tmp_path: Path, bad: bytes | None
) -> None:
    manifest = stage(repo)
    repo.finalize_snapshot(manifest)
    path = folder(tmp_path, manifest.snapshot_id) / "manifest.json"
    if bad is None:
        path.unlink()
    elif bad == b"wrong-id":
        path.write_bytes(replace(manifest, snapshot_id=uuid4()).to_json().encode())
    else:
        path.write_bytes(bad)
    with pytest.raises(ManifestValidationError):
        repo.list_snapshots()
    with pytest.raises(ManifestValidationError):
        repo.read_resource(manifest.snapshot_id, CATALOG)


def test_no_overwrite(
    repo: UnspecialtyRawDataRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest = stage(repo)
    identifier = manifest.snapshot_id
    monkeypatch.setattr(storage, "uuid4", lambda: identifier)
    with pytest.raises(SnapshotAlreadyExistsError):
        repo.create_snapshot()
    with pytest.raises(ResourceAlreadyExistsError):
        repo.save_resource(identifier, replace(resource(DETAIL), content=b"changed"))
    repo.finalize_snapshot(manifest)
    with pytest.raises(SnapshotAlreadyExistsError):
        repo.create_snapshot()
    with pytest.raises(SnapshotAlreadyExistsError):
        repo.finalize_snapshot(manifest)
    assert repo.read_resource(identifier, DETAIL) == BODY


@pytest.mark.parametrize(
    "name",
    [
        "../outside.json",
        "products/../../outside.json",
        "/absolute.json",
        "C:\\outside.json",
        r"\\server\share\file.json",
        "https://example.org/file.json",
        "manifest.json",
        "products/con.json",
        "products/AUX.json",
        "products/nul.json",
        "products/com1.json",
        "products/./blend.json",
        "products/blend.json:stream",
        "products\\blend.json",
        "products//blend.json",
        ".staging/other.json",
        "",
    ],
)
def test_path_boundary(repo: UnspecialtyRawDataRepository, name: str) -> None:
    identifier = repo.create_snapshot()
    with pytest.raises(InvalidPathError):
        repo.save_resource(identifier, resource(name))
    with pytest.raises(InvalidPathError):
        repo.read_resource(identifier, name)


def test_invalid_id(repo: UnspecialtyRawDataRepository) -> None:
    with pytest.raises(InvalidPathError):
        repo.read_manifest(UUID(int=0))


def test_partial_write(
    repo: UnspecialtyRawDataRepository, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    identifier = repo.create_snapshot()
    repo.save_resource(identifier, resource(CATALOG))
    staging = folder(tmp_path, identifier, staging=True)

    class BrokenStream:
        def __enter__(self) -> None:
            pass

        def __exit__(self, *args: object) -> None:
            pass

        def write(self, data: bytes) -> int:
            raise OSError("disk full")

    def fail(path: Path, mode: str) -> BrokenStream:
        assert mode == "xb"
        with open(path, mode) as stream:
            stream.write(b"partial")
        return BrokenStream()

    with monkeypatch.context() as patch:
        patch.setattr(Path, "open", fail)
        with pytest.raises(StorageError):
            repo.save_resource(identifier, resource(DETAIL))
    assert not (staging / DETAIL).exists()
    assert (staging / CATALOG).read_bytes() == BODY
    assert not repo.list_snapshots()


@pytest.mark.parametrize("step", ["manifest", "rename"])
def test_failed_publication(
    repo: UnspecialtyRawDataRepository,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    step: str,
) -> None:
    manifest = stage(repo)
    identifier = manifest.snapshot_id

    def fail(*args: object) -> None:
        raise PermissionError("private details")

    if step == "manifest":
        monkeypatch.setattr(storage, "_write_new", fail)
    else:
        monkeypatch.setattr(Path, "rename", fail)
    with pytest.raises(SnapshotFinalizationError) as caught:
        repo.finalize_snapshot(manifest)
    assert "private" not in str(caught.value)
    assert (folder(tmp_path, identifier, staging=True) / DETAIL).read_bytes() == BODY
    assert not folder(tmp_path, identifier).exists()
    assert not repo.list_snapshots()
    with pytest.raises(SnapshotNotFoundError):
        repo.read_manifest(identifier)


@pytest.mark.parametrize("junction", [False, True])
def test_block_link(
    repo: UnspecialtyRawDataRepository, tmp_path: Path, junction: bool
) -> None:
    identifier = repo.create_snapshot()
    outside = tmp_path / "outside"
    outside.mkdir()
    link = folder(tmp_path, identifier, staging=True) / "products"
    if junction:
        if sys.platform != "win32":
            pytest.skip("Windows junctions only")
        import _winapi

        _winapi.CreateJunction(str(outside), str(link))
    else:
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                pytest.skip("Windows symlink privilege unavailable")
            raise
    with pytest.raises(InvalidPathError):
        repo.save_resource(identifier, resource(DETAIL))
    assert not list(outside.iterdir())


@pytest.mark.parametrize("name", [CATALOG, "manifest.json"])
def test_block_replaced_file(
    repo: UnspecialtyRawDataRepository, tmp_path: Path, name: str
) -> None:
    manifest = stage(repo)
    repo.finalize_snapshot(manifest)
    path = folder(tmp_path, manifest.snapshot_id) / name
    outside = tmp_path / "external.json"
    outside.write_bytes(path.read_bytes())
    path.unlink()
    path.hardlink_to(outside)
    with pytest.raises(InvalidPathError):
        repo.read_resource(manifest.snapshot_id, CATALOG)


def test_verify_written_manifest(
    repo: UnspecialtyRawDataRepository, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    manifest = stage(repo)

    def corrupt(path: Path, content: bytes) -> None:
        path.write_bytes(content[:10])

    monkeypatch.setattr(storage, "_write_new", corrupt)
    with pytest.raises(SnapshotFinalizationError):
        repo.finalize_snapshot(manifest)
    assert not repo.list_snapshots()
    assert (
        folder(tmp_path, manifest.snapshot_id, staging=True) / CATALOG
    ).read_bytes() == BODY
