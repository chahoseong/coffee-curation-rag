import json
from datetime import UTC, datetime
from functools import partial
from pathlib import Path

import httpx2
import pytest

from coffee_curation.ingestion.pipelines.collection import (
    collect_unspecialty_monthly_pick,
)
from coffee_curation.ingestion.repositories.raw_data import RawDataRepository
from coffee_curation.ingestion.unspecialty.errors import CollectionError

ROOT = Path("data/raw/unspecialty/monthly-pick")
CATALOG = "https://api.unspecialty.com/ai/catalog.json"
BLEND = "https://api.unspecialty.com/ai/products/blend.json"
PEPPER = "https://api.unspecialty.com/ai/products/opepper-blend.json"


@pytest.fixture
def responses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> dict[str, httpx2.Response]:
    monkeypatch.chdir(tmp_path)
    catalog = {"sources": [{"categories": [{"file": BLEND}, {"file": PEPPER}]}]}
    responses = {
        CATALOG: httpx2.Response(200, content=json.dumps(catalog, indent=2).encode()),
        BLEND: httpx2.Response(200, content=' { "label": "블렌드" }\r\n'.encode()),
        PEPPER: httpx2.Response(200, content=b'{"label":"pepper"}'),
    }

    def handle(request: httpx2.Request) -> httpx2.Response:
        return responses[str(request.url)]

    client = partial(httpx2.Client, transport=httpx2.MockTransport(handle))
    monkeypatch.setattr(httpx2, "Client", client)
    return responses


def test_collects_and_persists_all_responses(
    responses: dict[str, httpx2.Response],
) -> None:
    before = datetime.now(UTC)
    snapshot = collect_unspecialty_monthly_pick()
    after = datetime.now(UTC)

    restored = RawDataRepository(ROOT).get_snapshot(snapshot.id)
    expected = {
        "catalog.json": CATALOG,
        "products/blend.json": BLEND,
        "products/opepper-blend.json": PEPPER,
    }
    assert snapshot.list_paths() == list(expected)
    for path, url in expected.items():
        content, metadata = snapshot.read(path)
        assert content == responses[url].content
        assert metadata["source_url"] == url
        timestamp = metadata["collected_at"]
        assert isinstance(timestamp, str)
        collected_at = datetime.fromisoformat(timestamp)
        assert collected_at.tzinfo == UTC
        assert before <= collected_at <= after
        assert restored.read(path) == (content, metadata)


def test_failed_collection_preserves_only_the_previous_snapshot(
    responses: dict[str, httpx2.Response],
) -> None:
    previous = collect_unspecialty_monthly_pick()
    original = previous.read("products/opepper-blend.json")
    responses[PEPPER] = httpx2.Response(503)

    with pytest.raises(CollectionError, match="503"):
        collect_unspecialty_monthly_pick()

    repository = RawDataRepository(ROOT)
    assert [snapshot.id for snapshot in repository.list_snapshots()] == [previous.id]
    restored = repository.get_snapshot(previous.id)
    assert restored.read("products/opepper-blend.json") == original


def test_repeated_collection_preserves_each_version(
    responses: dict[str, httpx2.Response],
) -> None:
    original = responses[BLEND].content
    first = collect_unspecialty_monthly_pick()
    updated = b'{"label":"updated"}'
    responses[BLEND] = httpx2.Response(200, content=updated)
    second = collect_unspecialty_monthly_pick()

    repository = RawDataRepository(ROOT)
    assert first.id != second.id
    assert {s.id for s in repository.list_snapshots()} == {first.id, second.id}
    assert repository.get_snapshot(first.id).read("products/blend.json")[0] == original
    assert repository.get_snapshot(second.id).read("products/blend.json")[0] == updated
