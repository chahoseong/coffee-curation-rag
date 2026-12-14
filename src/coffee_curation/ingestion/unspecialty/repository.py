from collections.abc import Iterator
from contextlib import contextmanager, suppress
from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid4

from .errors import (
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
from .manifest import (
    SOURCE,
    ResourceManifest,
    ResourceStatus,
    SnapshotManifest,
    SnapshotStatus,
    validate_resource_path,
)
from .resource import CollectedResource


@contextmanager
def _storage() -> Iterator[None]:
    try:
        yield
    except OSError:
        raise StorageError("Local snapshot operation failed.") from None


def _write_new(path: Path, content: bytes) -> None:
    stream = path.open("xb")
    try:
        with stream:
            if stream.write(content) != len(content):
                raise OSError("Incomplete write.")
    except OSError:
        with suppress(OSError):
            path.unlink()
        raise


def _verify(path: Path, entry: ResourceManifest) -> bytes:
    if not path.is_file():
        raise ResourceIntegrityError("Missing resource file.")
    content = path.read_bytes()
    if len(content) != entry.size_bytes or sha256(content).hexdigest() != entry.sha256:
        raise ResourceIntegrityError("Resource size or SHA-256 mismatch.")
    return content


def _read_manifest(folder: Path) -> SnapshotManifest:
    path = folder / "manifest.json"
    if not path.is_file():
        raise ManifestValidationError("Missing manifest.")
    try:
        manifest = SnapshotManifest.from_json(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        raise ManifestValidationError("Invalid manifest encoding.") from None
    if str(manifest.snapshot_id) != folder.name:
        raise ManifestValidationError("Snapshot ID does not match directory.")
    return manifest


class UnspecialtyRawDataRepository:
    """Store immutable snapshots under a caller-provided raw data root."""

    def __init__(self, root: Path) -> None:
        self._root = root.absolute()

    def _checked(self, path: Path) -> Path:
        # Paths are assembled only from literals, UUIDs and validated resource names.
        relative = path.relative_to(self._root)
        for part in (*reversed(relative.parents), relative):
            candidate = self._root / part
            if candidate.is_symlink() or candidate.is_junction():
                raise InvalidPathError("Linked snapshot path.")
        if path.is_file() and path.stat().st_nlink > 1:
            raise InvalidPathError("Multiple links to snapshot file.")
        return path

    def _folder(self, snapshot_id: UUID, *, staging: bool = False) -> Path:
        if not isinstance(snapshot_id, UUID) or snapshot_id.version != 4:
            raise InvalidPathError("Expected UUID v4.")
        area = ".staging" if staging else "snapshots"
        return self._checked(self._root / SOURCE / area / str(snapshot_id))

    def create_snapshot(self) -> UUID:
        with _storage():
            snapshot_id = uuid4()
            staging = self._folder(snapshot_id, staging=True)
            if self._folder(snapshot_id).exists():
                raise SnapshotAlreadyExistsError("Snapshot already published.")
            try:
                staging.mkdir(parents=True)
            except FileExistsError:
                if not staging.exists():
                    # An ancestor is a file, not a collision with this snapshot ID.
                    raise
                raise SnapshotAlreadyExistsError(
                    "Staging directory already exists."
                ) from None
        return snapshot_id

    def save_resource(
        self, snapshot_id: UUID, resource: CollectedResource
    ) -> ResourceManifest:
        validate_resource_path(resource.name)
        entry = ResourceManifest(
            url=resource.request_url,
            path=resource.name,
            collected_at=resource.received_at,
            generated_at=resource.generated_at,
            http_status=resource.status_code,
            content_type=resource.content_type,
            size_bytes=len(resource.content),
            sha256=sha256(resource.content).hexdigest(),
            etag=resource.etag,
            status=ResourceStatus.COMPLETED,
            error=None,
        )
        with _storage():
            staging = self._folder(snapshot_id, staging=True)
            if not staging.is_dir():
                raise SnapshotNotFoundError("Staging directory not found.")
            if (
                self._folder(snapshot_id).exists()
                or self._checked(staging / "manifest.json").exists()
            ):
                raise SnapshotAlreadyExistsError("Snapshot is closed for writes.")
            path = self._checked(staging / entry.path)
            path.parent.mkdir(exist_ok=True)
            try:
                _write_new(path, resource.content)
            except FileExistsError:
                raise ResourceAlreadyExistsError("Resource already exists.") from None
        return entry

    def _validate_files(self, staging: Path, manifest: SnapshotManifest) -> None:
        expected = {
            r.path for r in manifest.resources if r.status is ResourceStatus.COMPLETED
        }
        actual = set()
        for path in staging.iterdir():
            if self._checked(path).name == "products" and path.is_dir():
                for child in path.iterdir():
                    actual.add("products/" + self._checked(child).name)
            else:
                actual.add(path.name)
        if actual != expected:
            raise ResourceIntegrityError("Staged files do not match the manifest.")
        for entry in manifest.resources:
            if entry.status is ResourceStatus.COMPLETED:
                _verify(self._checked(staging / entry.path), entry)

    def finalize_snapshot(self, manifest: SnapshotManifest) -> None:
        """Publish only a consistent snapshot. Leave staging in place on failure."""
        with _storage():
            target = self._folder(manifest.snapshot_id)
            staging = self._folder(manifest.snapshot_id, staging=True)
            if target.exists():
                raise SnapshotAlreadyExistsError("Snapshot already published.")
            if not staging.is_dir():
                raise SnapshotNotFoundError("Staging directory not found.")
            self._validate_files(staging, manifest)
            try:
                path = self._checked(staging / "manifest.json")
                _write_new(path, manifest.to_json().encode("utf-8"))
                if _read_manifest(staging) != manifest:
                    raise SnapshotFinalizationError("Manifest verification failed.")
                target.parent.mkdir(exist_ok=True)
                if target.exists():
                    raise SnapshotAlreadyExistsError("Snapshot already published.")
                staging.rename(target)
            except (OSError, UnicodeError, ManifestValidationError):
                raise SnapshotFinalizationError("Could not publish snapshot.") from None

    def read_manifest(self, snapshot_id: UUID) -> SnapshotManifest:
        with _storage():
            folder = self._folder(snapshot_id)
            if not folder.is_dir():
                raise SnapshotNotFoundError("Snapshot not found.")
            self._checked(folder / "manifest.json")
            result = _read_manifest(folder)
        return result

    def list_snapshots(
        self, *, status: SnapshotStatus | None = None
    ) -> list[SnapshotManifest]:
        results = []
        with _storage():
            folder = self._checked(self._root / SOURCE / "snapshots")
            if not folder.exists():
                return []
            for path in folder.iterdir():
                if not self._checked(path).is_dir():
                    continue
                try:
                    identifier = UUID(path.name)
                except ValueError:
                    raise ManifestValidationError(
                        "Invalid snapshot directory."
                    ) from None
                if identifier.version != 4 or str(identifier) != path.name:
                    raise ManifestValidationError("Invalid snapshot directory.")
                manifest = self.read_manifest(identifier)
                if status is None or manifest.status == status:
                    results.append(manifest)
        return sorted(
            results, key=lambda m: (m.started_at, m.snapshot_id), reverse=True
        )

    def read_resource(self, snapshot_id: UUID, path: str) -> bytes:
        validate_resource_path(path)
        manifest = self.read_manifest(snapshot_id)
        with _storage():
            for entry in manifest.resources:
                if entry.path == path and entry.status is ResourceStatus.COMPLETED:
                    return _verify(
                        self._checked(self._folder(snapshot_id) / path), entry
                    )
        raise ResourceNotFoundError("Resource not available.")
