"""Batch orchestration and event validation."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID, uuid4

import httpx2
from filelock import FileLock, Timeout

from .access import Access, HostBudget
from .contracts import Source
from .models import (
    Artifact,
    Captured,
    Discovered,
    Discovery,
    Event,
    Excluded,
    Failed,
    Finished,
    Manifest,
    Scope,
    State,
    Task,
    now,
    outcome,
    totals,
)
from .registry import SOURCES
from .repository import Repository, Writer, safe


@dataclass(frozen=True)
class Request:
    sources: list[str]
    limit: int | None = None
    features: tuple[str, ...] = ()
    probe: bool = False

    def validate(self) -> None:
        if (
            not self.sources
            or len(set(self.sources)) != len(self.sources)
            or not set(self.sources) <= SOURCES.keys()
        ):
            raise ValueError("select distinct registered sources")
        if (self.limit is not None or self.features) and len(self.sources) != 1:
            raise ValueError("select one source with --limit or --with")
        spec = SOURCES[self.sources[0]]
        if self.limit is not None and (self.limit <= 0 or not spec.sampleable):
            raise ValueError("limit requires a sampleable source and a positive count")
        if len(set(self.features)) != len(self.features):
            raise ValueError("select distinct features")
        if not set(self.features) <= set(spec.features):
            raise ValueError("unsupported feature for this source")
        if self.probe and self.limit and self.limit > 3:
            raise ValueError("probe accepts at most 3 products")

    def scope(self, spec: Source) -> Scope:
        limit = self.limit or (1 if self.probe and spec.sampleable else None)
        return Scope(
            mode="sample" if limit else "source",
            limit=limit,
            features=list(self.features),
            range=spec.extent,
        )


# Never persist a body with obvious credentials. Keep failed pages out of storage.
SENSITIVE = re.compile(
    rb'(?i)(?:authorization:\s*bearer\s+\S+|-----BEGIN [A-Z ]*PRIVATE KEY-----|"(?:access_token|refresh_token|session_id|password)"\s*:\s*"[^"]+")'
)


class Recording:
    def __init__(self, writer: Writer):
        self.writer = writer
        self.pending: dict[str, Discovered] = {}
        self.found: set[str] = set()
        self.tasks: list[Task] = []
        self.artifacts: list[Artifact] = []
        self.issues: list[str] = []
        self.discovery: Discovery | None = None

    def accept(self, event: Event) -> None:
        if self.discovery is not None:
            raise ValueError("event after finish")
        if isinstance(event, Finished):
            self.discovery = event.discovery
            self.issues.extend(event.issues)
            return
        if isinstance(event, Discovered):
            if event.key in self.found or not self.found.issuperset(event.parents):
                raise ValueError("duplicate or invalid discovery")
            self.pending[event.key] = event
            self.found.add(event.key)
            self.writer.journal(key=event.key, role=event.role)
            return
        d = self.pending[event.key]
        reason = event.problem if isinstance(event, Captured) else event.reason
        artifact_id = None
        state: State
        if isinstance(event, Captured):
            p = event.payload
            if SENSITIVE.search(p.body):
                reason = "sensitive-response"
            else:
                artifact = self.writer.add(len(self.artifacts) + 1, p)
                artifact_id = artifact.id
                self.artifacts.append(artifact)
            state = "failed" if reason else "succeeded"
            attempts = p.attempts
        else:
            state = "excluded" if isinstance(event, Excluded) else "failed"
            attempts = event.attempts if isinstance(event, Failed) else []
        task = Task(
            key=d.key,
            role=d.role,
            parents=list(d.parents),
            ref=d.ref,
            status=state,
            reason=reason,
            attempts=attempts,
            artifact_id=artifact_id,
        )
        self.writer.journal(key=d.key, status=state, artifact_id=artifact_id)
        self.tasks.append(task)
        del self.pending[d.key]

    def finish(
        self,
        run: UUID,
        started: datetime,
        scope: Scope,
        spec: Source,
    ) -> Manifest:
        for d in self.pending.values():
            self.tasks.append(
                Task(
                    key=d.key,
                    role=d.role,
                    parents=list(d.parents),
                    ref=d.ref,
                    status="interrupted",
                    reason="incomplete",
                )
            )
        if self.discovery is None:
            self.issues.append("discovery-incomplete")
        discovery = self.discovery or Discovery(closed=False, basis=scope.range)
        return Manifest(
            snapshot_id=self.writer.id,
            run_id=run,
            source=self.writer.source,
            scope=scope,
            collector_version=spec.version,
            policy_ref="",
            retain_until=None,
            started_at=started,
            finished_at=now(),
            status=outcome(self.tasks, discovery, self.issues),
            tasks=self.tasks,
            artifacts=self.artifacts,
            counts=totals(self.tasks),
            issues=self.issues,
            discovery=discovery,
        )


def execute(
    access: Access, writer: Writer, spec: Source, scope: Scope, run: UUID
) -> tuple[Manifest, bool]:
    started = now()
    recording = Recording(writer)
    interrupted = False
    events: Iterator[Event] = iter(())
    try:
        try:
            events = spec.collect(access, scope)
        except Exception as exc:
            recording.issues.append("collector-" + type(exc).__name__)
        while True:
            try:
                event = next(events)
            except StopIteration:
                break
            except Exception as exc:
                recording.issues.append("collector-" + type(exc).__name__)
                break
            try:
                recording.accept(event)
            except (ValueError, KeyError):
                recording.issues.append("invalid-event")
                break
    except KeyboardInterrupt:
        recording.issues.append("cancelled")
        interrupted = True
    finally:
        if hasattr(events, "close"):
            try:
                events.close()
            except Exception as exc:
                recording.issues.append("collector-close-" + type(exc).__name__)
    m = recording.finish(run, started, scope, spec)
    snapshot = writer.commit(m)
    if not writer.root:
        # Re-read all captured bytes after collection without touching a client.
        snapshot.verify()
    return m, interrupted


def run(
    request: Request,
    repo: Repository,
    client: httpx2.Client,
    budget: HostBudget | None = None,
) -> dict[str, object]:
    request.validate()
    run_id = uuid4()
    results: list[dict[str, object]] = []
    report: dict[str, object] = {
        "run_id": str(run_id),
        "probe": request.probe,
        "started_at": now().isoformat(),
        "results": results,
    }
    limiter = budget or HostBudget(repo.root)
    code = 0
    for name in request.sources:
        spec = SOURCES[name]
        scope = request.scope(spec)
        row: dict[str, object] = {
            "source": name,
            "scope": scope.model_dump(),
            "snapshot_id": None,
        }
        results.append(row)
        if safe(repo.root, name, "REVOKED").exists():
            row.update(status="blocked", reason="source-revoked")
            code = 1
            continue
        try:
            lock = safe(repo.root, "locks", name.replace("/", "_") + ".lock")
            lock.parent.mkdir(parents=True, exist_ok=True)
            with FileLock(lock, timeout=0):
                staging = safe(repo.root, name, "staging")
                if staging.exists():
                    row["stale_staging"] = [
                        f.name for f in staging.iterdir() if f.is_dir()
                    ]
                writer = repo.begin(name, probe=request.probe)
                m, interrupted = execute(
                    Access(client, limiter, spec.allowed),
                    writer,
                    spec,
                    scope,
                    run_id,
                )
                row.update(
                    status=m.status,
                    counts=m.counts,
                    discovery=m.discovery.model_dump(),
                    issues=m.issues,
                    errors={
                        t.key: t.reason
                        for t in m.tasks
                        if t.status in ("failed", "interrupted")
                    },
                    artifacts=len(m.artifacts),
                    verified=True,
                )
                if not request.probe:
                    row["snapshot_id"] = str(m.snapshot_id)
                if interrupted:
                    code = 130
                    break
                if m.status != "complete":
                    code = 1
        except Timeout:
            row.update(status="blocked", reason="source-busy")
            code = 1
        except KeyboardInterrupt:
            row.update(status="failed", reason="cancelled")
            code = 130
            break
        except (OSError, ValueError, KeyError) as exc:
            row.update(
                status="failed", reason="storage-or-contract-" + type(exc).__name__
            )
            code = 1
            break
    report.update(finished_at=now().isoformat(), exit_code=code)
    if not request.probe:
        repo.result(run_id, report)
    return report
