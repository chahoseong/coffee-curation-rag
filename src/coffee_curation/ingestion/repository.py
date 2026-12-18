"""Local snapshots. No network imports or callbacks are required for replay."""

import hashlib
import json
import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID, uuid4

from pydantic import TypeAdapter

from .models import Artifact, Manifest, Payload, SourceKey, now


def digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def safe(root: Path, *names: str) -> Path:
    path = root
    for name in names:
        if Path(name).is_absolute() or ".." in Path(name).parts or ":" in name:
            raise ValueError("unsafe path")
        for part in Path(name).parts:
            path = path / part
            if path.is_symlink() or path.is_junction():
                raise ValueError("linked path")
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("unsafe path")
    return path


def atomic(path: Path, body: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{uuid4()}.tmp")
    with tmp.open("xb") as stream:
        stream.write(body)
        stream.flush()
        os.fsync(stream.fileno())
    tmp.replace(path)


def check_expiry(m: Manifest) -> None:
    if m.retain_until and m.retain_until <= now():
        raise ValueError("retention expired")


@dataclass
class Snapshot:
    manifest: Manifest
    folder: Path | None
    memory: dict[str, bytes] | None = None
    root: Path | None = None

    def read(self, artifact_id: str) -> bytes:
        check_expiry(self.manifest)
        a = next((a for a in self.manifest.artifacts if a.id == artifact_id), None)
        if a is None:
            raise KeyError(artifact_id)
        if self.folder is not None:
            # Recheck all ancestors and revocation even for a long-lived reader.
            if self.root:
                location = safe(
                    self.root,
                    self.manifest.source,
                    self.folder.parent.name,
                    str(self.manifest.snapshot_id),
                )
                if (
                    location != self.folder
                    or safe(self.root, self.manifest.source, "REVOKED").exists()
                ):
                    raise ValueError("snapshot access suspended")
            if self.folder.is_symlink() or self.folder.is_junction():
                raise ValueError("linked snapshot")
            path = safe(self.folder, a.path)
            if not path.is_file() or path.stat().st_nlink != 1:
                raise ValueError("invalid artifact file")
            body = path.read_bytes()
        else:
            assert self.memory is not None
            body = self.memory[a.id]
        if len(body) != a.size_bytes or digest(body) != a.sha256:
            raise ValueError("invalid artifact digest")
        return body

    def verify(self) -> None:
        check_expiry(self.manifest)
        if self.folder:
            directory = safe(self.folder, "artifacts")
            if {p.name for p in directory.iterdir()} != {
                f"{a.id}.bin" for a in self.manifest.artifacts
            }:
                raise ValueError("unexpected files")
        for a in self.manifest.artifacts:
            self.read(a.id)


@dataclass
class Selection:
    snapshot: Snapshot
    skipped: dict[str, str]


class NoUsableSnapshot(ValueError):
    def __init__(self, skipped: dict[str, str]):
        super().__init__("no usable snapshot")
        self.skipped = skipped


class Writer:
    def __init__(self, root: Path | None, source: str, snapshot_id: UUID):
        self.root = root
        self.source = source
        self.id = snapshot_id
        self.memory: dict[str, bytes] = {}
        self.staging = safe(root, source, "staging", str(self.id)) if root else None
        if self.staging:
            (self.staging / "artifacts").mkdir(parents=True)

    def journal(self, **event: object) -> None:
        if self.staging:
            with safe(self.staging, "progress.jsonl").open("a", encoding="utf8") as out:
                print(json.dumps(event, ensure_ascii=False), file=out)

    def add(self, seq: int, p: Payload) -> Artifact:
        ident = f"{seq:06d}"
        name = f"artifacts/{ident}.bin"
        artifact = Artifact(
            id=ident,
            path=name,
            media_type=p.media_type,
            origin=p.origin,
            representation=p.representation,
            access=p.access,
            received_at=p.received_at,
            generated_at=p.generated_at,
            size_bytes=len(p.body),
            sha256=digest(p.body),
        )
        if self.staging:
            atomic(safe(self.staging, name), p.body)
        else:
            self.memory[ident] = p.body
        return artifact

    def commit(self, m: Manifest) -> Snapshot:
        if m.snapshot_id != self.id or m.source != self.source:
            raise ValueError("writer mismatch")
        snapshot = Snapshot(m, self.staging, self.memory, self.root)
        snapshot.verify()
        if self.staging and self.root:
            final = safe(self.root, m.source, "snapshots", str(m.snapshot_id))
            final.parent.mkdir(parents=True, exist_ok=True)
            if final.exists():
                raise FileExistsError(final)
            atomic(
                safe(self.staging, "manifest.json"),
                m.model_dump_json(indent=2).encode(),
            )
            self.staging.rename(final)
            snapshot.folder = final
        return snapshot


class Repository:
    def __init__(self, root: Path = Path("data/raw")):
        if root.is_symlink() or root.is_junction():
            raise ValueError("linked root")
        self.root = root.resolve()

    def begin(self, source: str, *, probe: bool = False) -> Writer:
        return Writer(None if probe else self.root, source, uuid4())

    def list(self, source: str | None = None) -> Iterator[Manifest]:
        base = safe(self.root, source) if source else self.root
        pattern = "snapshots/*" if source else "*/*/snapshots/*"
        for item in sorted(base.glob(pattern)):
            yield self._load(item)

    def _load(self, item: Path) -> Manifest:
        path = safe(self.root, item.relative_to(self.root).as_posix(), "manifest.json")
        m = Manifest.model_validate_json(path.read_bytes())
        if item != self.root / m.source / "snapshots" / str(m.snapshot_id):
            raise ValueError("manifest identity mismatch")
        return m

    def verify(self, snapshot_id: UUID) -> Snapshot:
        paths = list(self.root.glob(f"*/*/snapshots/{snapshot_id}"))
        if len(paths) != 1:
            raise ValueError("snapshot not found or ambiguous")
        snapshot = Snapshot(self._load(paths[0]), paths[0], root=self.root)
        if (paths[0].parent.parent / "REVOKED").exists():
            raise ValueError("snapshot access suspended")
        snapshot.verify()
        return snapshot

    def open(
        self, snapshot_id: UUID, *, allow_sample: bool = False, diagnostic: bool = False
    ) -> Snapshot:
        snapshot = self.verify(snapshot_id)
        m = snapshot.manifest
        if not diagnostic and (
            m.status != "complete" or (m.scope.mode == "sample" and not allow_sample)
        ):
            raise ValueError("requires explicit sample or diagnostic access")
        return snapshot

    def select(self, source: str, snapshot_id: UUID | None = None) -> Selection:
        """Open a verified input offline. Only automatic selection may fall back."""
        TypeAdapter(SourceKey).validate_python(source)
        if safe(self.root, source, "REVOKED").exists():
            raise ValueError("snapshot access suspended")
        if snapshot_id is not None:
            snapshot = self.open(snapshot_id)
            if snapshot.manifest.source != source:
                raise ValueError("snapshot source mismatch")
            return Selection(snapshot, {})

        skipped: dict[str, str] = {}
        candidates: list[Manifest] = []
        base = safe(self.root, source, "snapshots")
        if base.exists():
            for item in sorted(base.iterdir()):
                try:
                    m = self._load(item)
                except (ValueError, OSError):
                    # A damaged manifest may not even have a readable timestamp.
                    skipped[item.name] = "invalid-manifest"
                    continue
                candidates.append(m)
        candidates.sort(key=lambda m: (m.finished_at, m.snapshot_id), reverse=True)
        for m in candidates:
            key = str(m.snapshot_id)
            if m.status != "complete":
                skipped[key] = m.status
            elif m.scope.mode == "sample":
                skipped[key] = "sample"
            elif m.retain_until and m.retain_until <= now():
                skipped[key] = "expired"
            else:
                try:
                    snapshot = self.open(m.snapshot_id)
                except (ValueError, OSError):
                    if safe(self.root, source, "REVOKED").exists():
                        raise ValueError("snapshot access suspended") from None
                    skipped[key] = "verification-failed"
                    continue
                return Selection(snapshot, skipped)
        raise NoUsableSnapshot(skipped)

    def result(self, run_id: UUID, report: dict[str, object]) -> None:
        atomic(
            safe(self.root, "runs", str(run_id), "result.json"),
            json.dumps(report, ensure_ascii=False, indent=2).encode(),
        )
