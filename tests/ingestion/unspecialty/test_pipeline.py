import json
from collections.abc import Iterator, Sequence
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

import httpx2
import pytest

from coffee_curation.ingestion.unspecialty import (
    CollectedResource,
    ErrorCode,
    ResourceStatus,
    SnapshotStatus,
    UnspecialtyCollectionPipeline,
    UnspecialtyCollector,
    UnspecialtyRawDataRepository,
    pipeline,
    repository,
)
from coffee_curation.ingestion.unspecialty.errors import (
    SnapshotFinalizationError,
    StorageError,
)

BASE = "https://api.unspecialty.com/ai/"
CATALOG = "catalog.json"
BLEND = "products/blend.json"
SECRET = "sensitive-response-data"
GENERATED = "2025-01-01T00:00:00Z"
CATALOG_BODY = json.dumps(
    {
        "generatedAt": GENERATED,
        "sources": [
            {
                "categories": [
                    {"slug": "blend", "file": BASE + BLEND},
                    {"slug": "easy", "file": BASE + "products/easy.json"},
                ]
            }
        ],
    },
    indent=2,
).encode()
DETAIL_BODY = (
    '{\r\n "generatedAt":"2025-01-01T01:00:00Z", "name":"테스트"\r\n}'.encode()
)


@pytest.fixture
def requests() -> list[str]:
    return []


@pytest.fixture
def replies() -> dict[str, httpx2.Response | httpx2.RequestError]:
    return {
        CATALOG: httpx2.Response(200, content=CATALOG_BODY),
        BLEND: httpx2.Response(200, content=DETAIL_BODY),
    }


@pytest.fixture(autouse=True)
def mock_http(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    requests: list[str],
    replies: dict[str, httpx2.Response | httpx2.RequestError],
) -> Iterator[None]:
    clients: list[httpx2.Client] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        path = str(request.url).removeprefix(BASE)
        requests.append(path)
        if path == BLEND:
            stored = list(
                (tmp_path / "unspecialty" / ".staging").glob("*/catalog.json")
            )
            assert len(stored) == 1 and stored[0].read_bytes() == CATALOG_BODY
        result = replies[path]
        if isinstance(result, httpx2.RequestError):
            raise result
        return result

    def create() -> httpx2.Client:
        clients.append(httpx2.Client(transport=httpx2.MockTransport(handle)))
        return clients[-1]

    monkeypatch.setattr(pipeline, "_create_client", create)
    yield
    assert all(client.is_closed for client in clients)


def test_run(tmp_path: Path, requests: list[str]) -> None:
    before = datetime.now(UTC)
    manifest = UnspecialtyCollectionPipeline(tmp_path).run()
    assert before <= manifest.started_at <= manifest.completed_at <= datetime.now(UTC)
    assert manifest.scope == ("blend",)
    assert manifest.status is SnapshotStatus.COMPLETED
    assert manifest.error is None
    repo = UnspecialtyRawDataRepository(tmp_path)
    assert repo.list_snapshots() == [manifest]
    assert requests == [CATALOG, BLEND]
    for entry, body in zip(
        manifest.resources, (CATALOG_BODY, DETAIL_BODY), strict=True
    ):
        assert entry.status is ResourceStatus.COMPLETED
        assert entry.sha256 == sha256(body).hexdigest()
        assert repo.read_resource(manifest.snapshot_id, entry.path) == body


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        (httpx2.ConnectError(SECRET), ErrorCode.REQUEST_ERROR),
        (httpx2.ReadTimeout(SECRET), ErrorCode.REQUEST_ERROR),
        (httpx2.Response(503, text=SECRET), ErrorCode.HTTP_ERROR),
        (httpx2.Response(200, text=SECRET), ErrorCode.INVALID_RESPONSE),
        (
            httpx2.Response(200, json={"generatedAt": SECRET}),
            ErrorCode.INVALID_RESPONSE,
        ),
    ],
)
@pytest.mark.parametrize("path", [CATALOG, BLEND])
def test_failed_response(
    tmp_path: Path,
    requests: list[str],
    replies: dict[str, httpx2.Response | httpx2.RequestError],
    failure: httpx2.Response | httpx2.RequestError,
    code: ErrorCode,
    path: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(pipeline, "_CATEGORIES", ("blend", "easy"))
    if isinstance(failure, httpx2.Response):
        failure.headers["ETag"] = '"v1"'
    replies[path] = failure
    manifest = UnspecialtyCollectionPipeline(tmp_path).run()
    repo = UnspecialtyRawDataRepository(tmp_path)
    assert repo.list_snapshots(status=SnapshotStatus.FAILED) == [manifest]
    assert manifest.error and manifest.error.code == code
    assert SECRET not in manifest.to_json()
    assert requests == ([CATALOG] if path == CATALOG else [CATALOG, BLEND])
    failed = manifest.resources[len(requests) - 1]
    assert failed.path == path and failed.url == BASE + path
    assert failed.error and failed.error.code == code
    assert failed.generated_at is None
    if isinstance(failure, httpx2.Response):
        assert failed.http_status == failure.status_code
        assert failed.collected_at
        assert failed.content_type == failure.headers["content-type"]
        assert failed.etag == '"v1"'
    else:
        assert failed.http_status is None and failed.collected_at is None
    assert all(
        r.status is ResourceStatus.NOT_ATTEMPTED
        for r in manifest.resources[len(requests) :]
    )
    if path == BLEND:
        assert repo.read_resource(manifest.snapshot_id, CATALOG) == CATALOG_BODY


def test_discovery_failure(
    tmp_path: Path,
    requests: list[str],
    replies: dict[str, httpx2.Response | httpx2.RequestError],
) -> None:
    replies[CATALOG] = httpx2.Response(
        200,
        content=CATALOG_BODY.replace(
            BASE.encode(), ("https://example.org/" + SECRET).encode()
        ),
    )
    manifest = UnspecialtyCollectionPipeline(tmp_path).run()
    assert manifest.error and manifest.error.code == ErrorCode.DISCOVERY_ERROR
    assert requests == [CATALOG]
    assert manifest.resources[1].path == BLEND and manifest.resources[1].url is None
    assert SECRET not in manifest.to_json()


@pytest.mark.parametrize("name", [CATALOG, BLEND, "manifest.json", "rename"])
def test_storage_failure(
    tmp_path: Path, requests: list[str], name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = repository._write_new
    calls = []

    def write(path: Path, content: bytes) -> None:
        if path.name == Path(name).name:
            calls.append(name)
            raise OSError(SECRET)
        original(path, content)

    def fail_move(*args: object) -> None:
        calls.append(name)
        raise PermissionError(SECRET)

    monkeypatch.setattr(repository, "_write_new", write)
    if name == "rename":
        monkeypatch.setattr(Path, "rename", fail_move)
    repo = UnspecialtyRawDataRepository(tmp_path)
    job = UnspecialtyCollectionPipeline(tmp_path)
    if name in (CATALOG, BLEND):
        result = job.run()
        assert repo.list_snapshots(status=SnapshotStatus.FAILED) == [result]
        assert SECRET not in result.to_json()
        entry = result.resources[0 if name == CATALOG else 1]
        assert entry.error and entry.error.code == ErrorCode.STORAGE_ERROR
        assert entry.http_status == 200 and entry.collected_at and entry.generated_at
        assert entry.size_bytes is None and entry.sha256 is None
        if name == CATALOG:
            assert result.resources[1].status == ResourceStatus.NOT_ATTEMPTED
        else:
            assert repo.read_resource(result.snapshot_id, CATALOG) == CATALOG_BODY
    else:
        with pytest.raises(SnapshotFinalizationError):
            job.run()
        assert not repo.list_snapshots()
        assert list((tmp_path / "unspecialty" / ".staging").glob("*/catalog.json"))
    assert calls == [name]
    assert requests == ([CATALOG] if name == CATALOG else [CATALOG, BLEND])


def test_create_failure(tmp_path: Path, requests: list[str]) -> None:
    (tmp_path / "unspecialty").write_bytes(b"blocked")
    with pytest.raises(StorageError):
        UnspecialtyCollectionPipeline(tmp_path).run()
    assert not requests


def test_incomplete_iterator(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def empty(
        self: UnspecialtyCollector, categories: Sequence[str]
    ) -> Iterator[CollectedResource]:
        return iter(())

    monkeypatch.setattr(UnspecialtyCollector, "collect", empty)
    result = UnspecialtyCollectionPipeline(tmp_path).run()
    assert result.error and result.error.code == ErrorCode.INVALID_RESPONSE
    assert result.resources[1].status is ResourceStatus.NOT_ATTEMPTED
