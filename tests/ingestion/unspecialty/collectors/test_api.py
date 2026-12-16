import json
from datetime import UTC, datetime
from functools import partial

import httpx2
import pytest

from coffee_curation.ingestion.unspecialty.collectors.api import UnspecialtyApiCollector
from coffee_curation.ingestion.unspecialty.errors import CollectionError

CATALOG = "https://api.unspecialty.com/ai/catalog.json"
BLEND = "https://api.unspecialty.com/ai/products/blend.json"
NEW_CATEGORY = "https://api.unspecialty.com/ai/products/future-2027.json"
PEPPER = "https://api.unspecialty.com/ai/products/opepper-blend.json"


def mock_api(
    monkeypatch: pytest.MonkeyPatch,
    responses: dict[str, httpx2.Response | httpx2.RequestError],
) -> list[str]:
    requested: list[str] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        assert request.method == "GET"
        url = str(request.url)
        requested.append(url)
        response = responses[url]
        if isinstance(response, httpx2.RequestError):
            raise response
        return response

    client = partial(httpx2.Client, transport=httpx2.MockTransport(handle))
    monkeypatch.setattr(httpx2, "Client", client)
    return requested


def catalog_response(*urls: str) -> httpx2.Response:
    categories = [{"file": url} for url in urls]
    return httpx2.Response(200, json={"sources": [{"categories": categories}]})


def test_collects_each_file_on_demand_across_price_lists(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    catalog = {
        "sources": [
            {
                "productNo": 10,
                "pageUrl": "https://unspecialty.com/product/10",
                "categories": [{"file": BLEND}, {"file": NEW_CATEGORY}],
                "products": [
                    {
                        "referenceImage": "https://example.org/photo.png",
                        "cartUrl": "https://unspecialty.com/cart",
                    }
                ],
            },
            {"productNo": 20, "categories": [{"file": BLEND}, {"file": PEPPER}]},
        ]
    }
    bodies = {
        CATALOG: json.dumps(catalog, indent=4).encode() + b"\r\n",
        BLEND: ' { "label": "블렌드" }\n'.encode(),
        NEW_CATEGORY: b'{ "products": [], "values": [3.14, null, "NaN"] }',
        PEPPER: b'{"label":"\\ud6c4\\ucd94"}',
    }
    requested = mock_api(
        monkeypatch,
        {url: httpx2.Response(200, content=body) for url, body in bodies.items()},
    )

    results = UnspecialtyApiCollector().collect()
    assert not requested
    paths = [
        "catalog.json",
        "products/blend.json",
        "products/future-2027.json",
        "products/opepper-blend.json",
    ]
    for index, (url, path) in enumerate(zip(bodies, paths, strict=True), start=1):
        before = datetime.now(UTC)
        data = next(results)
        assert before <= data.collected_at <= datetime.now(UTC)
        assert data.collected_at.tzinfo == UTC
        assert data.path == path
        assert data.source_url == url
        assert data.content == bodies[url]
        assert requested == list(bodies)[:index]
    assert list(results) == []
    assert requested == list(bodies)


@pytest.mark.parametrize("sources", [[], [{"categories": []}]])
def test_empty_catalog_returns_only_catalog(
    monkeypatch: pytest.MonkeyPatch, sources: list[object]
) -> None:
    requested = mock_api(
        monkeypatch, {CATALOG: httpx2.Response(200, json={"sources": sources})}
    )
    paths = [data.path for data in UnspecialtyApiCollector().collect()]
    assert paths == ["catalog.json"]
    assert requested == [CATALOG]


@pytest.mark.parametrize(
    ("failure", "reason"),
    [
        (httpx2.Response(503), "503"),
        (httpx2.Response(206, json={}), "206"),
        (httpx2.ReadTimeout("read timed out"), "read timed out"),
        (httpx2.Response(200, content=b"<html>error</html>"), "JSON"),
        (httpx2.Response(200, content=b'{"value": NaN}'), "JSON"),
        (httpx2.Response(200, content=b'{"value": Infinity}'), "JSON"),
        (httpx2.Response(200, content=b'{"value": -Infinity}'), "JSON"),
        (httpx2.Response(302, headers={"Location": "https://example.org/"}), "302"),
    ],
)
def test_detail_failure_preserves_prior_results_and_stops(
    monkeypatch: pytest.MonkeyPatch,
    failure: httpx2.Response | httpx2.RequestError,
    reason: str,
) -> None:
    requested = mock_api(
        monkeypatch,
        {
            CATALOG: catalog_response(BLEND, NEW_CATEGORY, PEPPER),
            BLEND: httpx2.Response(200, content=b'{"products":[]}'),
            NEW_CATEGORY: failure,
        },
    )
    results = UnspecialtyApiCollector().collect()
    catalog = next(results)
    blend = next(results)
    with pytest.raises(CollectionError) as exc:
        next(results)
    assert NEW_CATEGORY in str(exc.value)
    assert reason in str(exc.value)
    assert catalog.source_url == CATALOG
    assert blend.content == b'{"products":[]}'
    assert list(results) == []
    assert requested == [CATALOG, BLEND, NEW_CATEGORY]


@pytest.mark.parametrize(
    "content",
    [
        b"{",
        b'{"sources": [], "value": NaN}',
        b'{"sources": [], "value": Infinity}',
        b'{"sources": [], "value": -Infinity}',
    ],
)
def test_invalid_catalog_json_fails_before_returning_data(
    monkeypatch: pytest.MonkeyPatch, content: bytes
) -> None:
    requested = mock_api(monkeypatch, {CATALOG: httpx2.Response(200, content=content)})
    with pytest.raises(CollectionError, match="JSON") as exc:
        next(UnspecialtyApiCollector().collect())
    assert CATALOG in str(exc.value)
    assert requested == [CATALOG]


@pytest.mark.parametrize(
    ("catalog", "location"),
    [
        ({}, "sources"),
        ({"sources": [{}]}, "sources[0].categories"),
        ({"sources": [{"categories": [{}]}]}, "sources[0].categories[0].file"),
    ],
)
def test_missing_discovery_field_reports_location(
    monkeypatch: pytest.MonkeyPatch, catalog: object, location: str
) -> None:
    requested = mock_api(monkeypatch, {CATALOG: httpx2.Response(200, json=catalog)})
    results = UnspecialtyApiCollector().collect()
    assert next(results).source_url == CATALOG
    with pytest.raises(CollectionError) as exc:
        next(results)
    assert CATALOG in str(exc.value)
    assert location in str(exc.value)
    assert requested == [CATALOG]


@pytest.mark.parametrize(
    "file",
    [
        "https://example.org/ai/products/blend.json",
        "http://api.unspecialty.com/ai/products/blend.json",
        "https://api.unspecialty.com/ai/product/10",
        "https://api.unspecialty.com/ai/products/photo.png",
        "https://api.unspecialty.com/ai/products/../cart.json",
        "https://api.unspecialty.com/ai/products/%2e%2e%2fcart.json",
        BLEND + "?cart=1",
        BLEND + "?token=private-test-token",
        "https://user:test-password@api.unspecialty.com/ai/products/blend.json",
    ],
)
def test_rejects_out_of_scope_file_before_request(
    monkeypatch: pytest.MonkeyPatch, file: str
) -> None:
    requested = mock_api(
        monkeypatch,
        {
            CATALOG: catalog_response(BLEND, file, PEPPER),
            BLEND: httpx2.Response(200, json={}),
        },
    )
    results = UnspecialtyApiCollector().collect()
    assert next(results).source_url == CATALOG
    assert next(results).source_url == BLEND
    with pytest.raises(CollectionError) as exc:
        next(results)
    assert str(exc.value) == (
        f"{CATALOG} - invalid detail URL at sources[0].categories[1].file"
    )
    assert requested == [CATALOG, BLEND]
