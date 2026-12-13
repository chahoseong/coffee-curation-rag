import json
import traceback
from collections.abc import Iterator
from datetime import UTC, datetime

import httpx2
import pytest

from coffee_curation.ingestion.unspecialty import UnspecialtyCollector
from coffee_curation.ingestion.unspecialty import collector as collector_module
from coffee_curation.ingestion.unspecialty.errors import (
    CollectionConnectionError,
    CollectionError,
    CollectionHTTPError,
    CollectionTimeoutError,
    DisallowedEndpointError,
    EndpointDiscoveryError,
    InvalidJSONError,
    InvalidResourceError,
)

BASE = "https://api.unspecialty.com/ai/"
CATALOG = BASE + "catalog.json"
BLEND = BASE + "products/blend.json"
SINGLE = BASE + "products/single-origin.json"
SECRET = "private-test-token"
DETAIL = (
    '{\r\n  "generatedAt": "2025-01-02T10:00:00+09:00",'
    ' "products": [{"name": "가상 원두"}] }\r\n'
).encode()


def catalog(*files: str | None) -> bytes:
    sources = [
        {
            "categories": [
                {"slug": "blend", **({"file": url} if url is not None else {})},
                {"slug": "single-origin", "file": SINGLE},
                {"slug": "easy", "file": BASE + "products/easy.json"},
            ],
            "pageUrl": "https://example.org/store",
            "priceListJson": "https://example.org/list",
            "products": [
                {
                    "cartUrl": "https://example.org/cart",
                    "referenceImage": "https://example.org/image",
                }
            ],
        }
        for url in files
    ]
    return json.dumps(
        {"generatedAt": "2025-01-02T00:00:00Z", "sources": sources}, indent=2
    ).encode()


@pytest.fixture
def requests() -> list[str]:
    return []


@pytest.fixture
def responses() -> dict[str, httpx2.Response | httpx2.RequestError]:
    return {
        CATALOG: httpx2.Response(200, content=catalog(BLEND)),
        BLEND: httpx2.Response(
            200,
            content=DETAIL,
            headers={
                "Content-Type": "application/json; charset=utf-8",
                "ETag": 'W/"abc"',
            },
        ),
        SINGLE: httpx2.Response(200, content=DETAIL),
    }


@pytest.fixture
def collector(
    requests: list[str], responses: dict[str, httpx2.Response | httpx2.RequestError]
) -> Iterator[UnspecialtyCollector]:
    def handle(request: httpx2.Request) -> httpx2.Response:
        url = str(request.url)
        requests.append(url)
        assert request.method == "GET"
        assert request.headers["Accept-Encoding"] == "identity"
        assert "Authorization" not in request.headers
        assert "Cookie" not in request.headers
        assert request.extensions["timeout"] == httpx2.Timeout(10).as_dict()
        result = responses[url]
        if isinstance(result, httpx2.RequestError):
            raise result
        return result

    with httpx2.Client(
        transport=httpx2.MockTransport(handle),
        follow_redirects=True,
        params={"token": SECRET},
        auth=("user", SECRET),
        cookies={"session": SECRET},
    ) as client:
        yield UnspecialtyCollector(client)
        assert not client.is_closed


def test_default_scope_is_read_only(collector: UnspecialtyCollector) -> None:
    assert collector.scope == ("blend",)
    with pytest.raises(AttributeError):
        collector.scope = ("easy",)  # type: ignore[misc]  # Verify runtime enforcement.


def test_sequential_bytes_and_metadata(
    collector: UnspecialtyCollector, requests: list[str]
) -> None:
    before = datetime.now(UTC)
    results = collector.collect()
    assert requests == []
    first = next(results)
    assert requests == [CATALOG]
    assert first.name == "catalog.json"
    assert first.request_url == CATALOG
    assert first.content == catalog(BLEND)
    assert first.generated_at == datetime(2025, 1, 2, tzinfo=UTC)
    assert first.content_type is first.etag is None
    second = next(results)
    assert list(results) == []
    assert requests == [CATALOG, BLEND]
    assert second.name == "products/blend.json"
    assert second.request_url == BLEND
    assert second.content == DETAIL
    assert second.generated_at == datetime(2025, 1, 2, 1, tzinfo=UTC)
    assert second.generated_at.tzinfo is UTC
    assert before <= first.received_at <= second.received_at <= datetime.now(UTC)
    assert first.status_code == second.status_code == 200
    assert second.content_type == "application/json; charset=utf-8"
    assert second.etag == 'W/"abc"'


@pytest.mark.parametrize(
    ("categories", "expected"),
    [
        ([], [CATALOG]),
        (["single-origin", "blend", "single-origin"], [CATALOG, SINGLE, BLEND]),
    ],
)
def test_order_and_duplicates(
    monkeypatch: pytest.MonkeyPatch,
    collector: UnspecialtyCollector,
    requests: list[str],
    responses: dict[str, httpx2.Response | httpx2.RequestError],
    categories: list[str],
    expected: list[str],
) -> None:
    responses[CATALOG] = httpx2.Response(200, content=catalog(BLEND, BLEND))
    monkeypatch.setattr(collector_module, "_CATEGORIES", tuple(categories))
    assert collector.scope == tuple(dict.fromkeys(categories))
    assert [item.request_url for item in collector.collect()] == expected
    assert requests == expected


@pytest.mark.parametrize(
    "url",
    [
        "https://example.org/ai/products/blend.json",
        BLEND.replace("https:", "http:"),
        BASE + "cart.json",
        BASE + "products/../products/blend.json",
        SINGLE,
        BLEND + "?token=" + SECRET,
        BLEND + "#fragment",
        BLEND.replace("api.", "user:password@api."),
        BLEND.replace(".com/", ".com:443/"),
    ],
)
def test_disallowed_endpoint(
    collector: UnspecialtyCollector,
    requests: list[str],
    responses: dict[str, httpx2.Response | httpx2.RequestError],
    url: str,
) -> None:
    responses[CATALOG] = httpx2.Response(200, content=catalog(url))
    with pytest.raises(DisallowedEndpointError) as error:
        list(collector.collect())
    assert url not in str(error.value)
    assert requests == [CATALOG]


@pytest.mark.parametrize(
    ("slug", "body", "error"),
    [
        ("unknown", catalog(BLEND), EndpointDiscoveryError),
        ("blend", catalog(None), EndpointDiscoveryError),
        ("blend", catalog(BLEND, SINGLE), EndpointDiscoveryError),
        ("../cart", catalog(BLEND), DisallowedEndpointError),
        ("blend", b'{"generatedAt":"2025-01-02T00:00:00Z"}', EndpointDiscoveryError),
    ],
)
def test_discovery_failure(
    monkeypatch: pytest.MonkeyPatch,
    collector: UnspecialtyCollector,
    requests: list[str],
    responses: dict[str, httpx2.Response | httpx2.RequestError],
    slug: str,
    body: bytes,
    error: type[CollectionError],
) -> None:
    responses[CATALOG] = httpx2.Response(200, content=body)
    monkeypatch.setattr(collector_module, "_CATEGORIES", (slug, "single-origin"))
    results = collector.collect()
    assert next(results).content == body
    with pytest.raises(error) as caught:
        next(results)
    assert type(caught.value) is error
    assert requests == [CATALOG]


@pytest.mark.parametrize(
    ("failure", "error"),
    [
        (httpx2.ConnectError(SECRET), CollectionConnectionError),
        (httpx2.ConnectTimeout(SECRET), CollectionTimeoutError),
        (httpx2.ReadTimeout(SECRET), CollectionTimeoutError),
        (
            httpx2.Response(302, headers={"Location": "https://example.org/" + SECRET}),
            CollectionHTTPError,
        ),
        (httpx2.Response(404, text=SECRET), CollectionHTTPError),
        (httpx2.Response(503, text=SECRET), CollectionHTTPError),
        (httpx2.Response(200, text=SECRET), InvalidJSONError),
        (httpx2.Response(200, content=b"\\xff"), InvalidJSONError),
        (httpx2.Response(200, content=b'{"value": NaN}'), InvalidJSONError),
        (httpx2.Response(200, json=[]), InvalidResourceError),
        (httpx2.Response(200, json={}), InvalidResourceError),
        (httpx2.Response(200, json={"generatedAt": SECRET}), InvalidResourceError),
        (
            httpx2.Response(200, json={"generatedAt": "2025-01-02T00:00:00"}),
            InvalidResourceError,
        ),
    ],
)
def test_catalog_failure_stops_and_redacts(
    collector: UnspecialtyCollector,
    requests: list[str],
    responses: dict[str, httpx2.Response | httpx2.RequestError],
    failure: httpx2.Response | httpx2.RequestError,
    error: type[CollectionError],
) -> None:
    responses[CATALOG] = failure
    with pytest.raises(error) as caught:
        list(collector.collect())
    assert SECRET not in "".join(traceback.format_exception(caught.value))
    assert requests == [CATALOG]


@pytest.mark.parametrize("failed_url", [BLEND, SINGLE])
def test_detail_failure_preserves_previous_resources(
    monkeypatch: pytest.MonkeyPatch,
    collector: UnspecialtyCollector,
    requests: list[str],
    responses: dict[str, httpx2.Response | httpx2.RequestError],
    failed_url: str,
) -> None:
    responses[failed_url] = httpx2.Response(503, text=SECRET)
    monkeypatch.setattr(
        collector_module, "_CATEGORIES", ("blend", "single-origin", "easy")
    )
    results = collector.collect()
    saved = [next(results)]
    if failed_url == SINGLE:
        saved.append(next(results))
    with pytest.raises(CollectionHTTPError, match="503"):
        next(results)
    assert list(results) == []
    assert saved[0].content == catalog(BLEND)
    if failed_url == SINGLE:
        assert saved[1].content == DETAIL
    assert requests == [item.request_url for item in saved] + [failed_url]


@pytest.mark.parametrize(
    ("slug", "error"),
    [("unknown", EndpointDiscoveryError), ("single-origin", InvalidJSONError)],
)
def test_late_failure_stops_before_next_category(
    monkeypatch: pytest.MonkeyPatch,
    collector: UnspecialtyCollector,
    requests: list[str],
    responses: dict[str, httpx2.Response | httpx2.RequestError],
    slug: str,
    error: type[CollectionError],
) -> None:
    responses[SINGLE] = httpx2.Response(200, text=SECRET)
    monkeypatch.setattr(collector_module, "_CATEGORIES", ("blend", slug, "easy"))
    results = collector.collect()
    first, second = next(results), next(results)
    with pytest.raises(error) as caught:
        next(results)
    assert SECRET not in str(caught.value)
    assert (first.content, second.content) == (catalog(BLEND), DETAIL)
    assert list(results) == []
    assert requests == [CATALOG, BLEND] + ([SINGLE] if slug == "single-origin" else [])
