import json
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path, PureWindowsPath
from uuid import UUID, uuid4


def _checked_path(path: Path) -> Path:
    # The repository root is already resolved. Reject links below it.
    if path.resolve() != path:
        raise ValueError(f"Redirected repository path: {path}")
    return path


def _validate_path(path: str) -> None:
    """Require slash-separated relative paths without Windows aliases or streams."""
    if any(char in path for char in ("\\", ":", "\0")):
        raise ValueError(f"Invalid relative data path: {path!r}")
    for part in path.split("/"):
        if (
            part in ("", ".", "..")
            or part.endswith((".", " "))
            or PureWindowsPath(part).is_reserved()
        ):
            raise ValueError(f"Invalid relative data path: {path!r}")


class Snapshot:
    """A collection of raw files that can only be written during creation."""

    def __init__(
        self,
        id: UUID,
        created_at: datetime,
        directory: Path,
        files: dict[str, dict[str, object]],
        *,
        writable: bool = False,
    ) -> None:
        self._id = id
        self._created_at = created_at
        self._directory = directory
        self._files = files
        self._writable = writable

    @property
    def id(self) -> UUID:
        return self._id

    @property
    def created_at(self) -> datetime:
        return self._created_at

    def save(self, path: str, content: bytes, metadata: dict[str, object]) -> None:
        if not self._writable:
            raise RuntimeError(f"Snapshot {self.id} is read-only")
        _validate_path(path)
        target = _checked_path(self._directory / "data" / path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as file:
            file.write(content)
        self._files[path] = deepcopy(metadata)

    def read(self, path: str) -> tuple[bytes, dict[str, object]]:
        _validate_path(path)
        if path not in self._files:
            raise FileNotFoundError(f"No file {path!r} in snapshot {self.id}")
        target = _checked_path(self._directory / "data" / path)
        return target.read_bytes(), deepcopy(self._files[path])

    def list_paths(self) -> list[str]:
        return list(self._files)


class RawDataRepository:
    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    @contextmanager
    def create_snapshot(self) -> Iterator[Snapshot]:
        """Publish the entire snapshot by renaming its directory on success."""
        snapshot_id = uuid4()
        staging = _checked_path(self._root / ".staging" / str(snapshot_id))
        destination = self._root / str(snapshot_id)
        snapshot = Snapshot(snapshot_id, datetime.now(UTC), staging, {}, writable=True)
        staging.mkdir(parents=True)
        try:
            (staging / "data").mkdir()
            yield snapshot
            manifest = {
                "id": str(snapshot.id),
                "created_at": snapshot.created_at.isoformat(),
                "files": snapshot._files,
            }
            manifest_path = _checked_path(staging / "manifest.json")
            with manifest_path.open("x", encoding="utf-8") as file:
                json.dump(manifest, file, ensure_ascii=False, allow_nan=False, indent=2)
            staging.rename(destination)
            snapshot._directory = destination
        except BaseException as error:
            try:
                shutil.rmtree(_checked_path(staging))
            except (OSError, ValueError) as cleanup_error:
                error.add_note(f"Could not remove {staging}: {cleanup_error}")
            raise
        finally:
            snapshot._writable = False

    def get_snapshot(self, id: UUID) -> Snapshot:
        if not isinstance(id, UUID):
            raise TypeError("Snapshot ID must be a UUID")
        directory = self._root / str(id)
        manifest = _checked_path(directory / "manifest.json")
        with manifest.open(encoding="utf-8") as file:
            document = json.load(file)
        if UUID(document["id"]) != id:
            raise ValueError(f"Snapshot ID mismatch in {manifest}")
        created_at = datetime.fromisoformat(document["created_at"])
        if created_at.utcoffset() != timedelta(0):
            raise ValueError(f"Expected UTC creation time in {manifest}")
        files = document["files"]
        if not isinstance(files, dict):
            raise ValueError(f"Invalid file index in {manifest}")
        for path, metadata in files.items():
            _validate_path(path)
            if not isinstance(metadata, dict):
                raise ValueError(f"Invalid metadata for {path!r} in {manifest}")
        return Snapshot(id, created_at, directory, files)

    def list_snapshots(self) -> list[Snapshot]:
        """Return published snapshots, newest first, breaking ties by UUID."""
        if not self._root.exists():
            return []
        snapshots = []
        for entry in self._root.iterdir():
            try:
                snapshot_id = UUID(entry.name)
            except ValueError:
                continue
            if str(snapshot_id) != entry.name:
                continue
            if _checked_path(entry / "manifest.json").is_file():
                snapshots.append(self.get_snapshot(snapshot_id))
        return sorted(snapshots, key=lambda s: (s.created_at, s.id), reverse=True)

    def get_latest_snapshot(self) -> Snapshot | None:
        snapshots = self.list_snapshots()
        return snapshots[0] if snapshots else None
