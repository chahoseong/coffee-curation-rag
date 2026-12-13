import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Final, Never

import httpx2

from .errors import (
    CollectionConnectionError,
    CollectionHTTPError,
    CollectionTimeoutError,
    DisallowedEndpointError,
    EndpointDiscoveryError,
    InvalidJSONError,
    InvalidResourceError,
)
from .resource import CollectedResource

_BASE = "https://api.unspecialty.com/ai/"
_CATEGORIES: Final[tuple[str, ...]] = ("blend",)


def _reject_constant(value: str) -> Never:
    # Python's JSON decoder otherwise accepts NaN and Infinity.
    raise ValueError


def _parse(content: bytes, name: str) -> tuple[dict[str, object], datetime]:
    try:
        data = json.loads(content.decode("utf-8-sig"), parse_constant=_reject_constant)
    except (ValueError, RecursionError):
        raise InvalidJSONError(f"Invalid JSON in {name}.") from None

    if not isinstance(data, dict):
        raise InvalidResourceError(f"Expected a JSON object in {name}.")
    timestamp = data.get("generatedAt")
    try:
        if not isinstance(timestamp, str):
            raise ValueError
        generated = datetime.fromisoformat(timestamp)
        if generated.tzinfo is None:
            raise ValueError
        return data, generated.astimezone(UTC)
    except (ValueError, OverflowError):
        raise InvalidResourceError(f"Invalid generatedAt in {name}.") from None


def _discover(catalog: dict[str, object], slug: str) -> str:
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise DisallowedEndpointError("Invalid category slug.")
    sources = catalog.get("sources")
    if not isinstance(sources, list):
        raise EndpointDiscoveryError("Missing sources in catalog.json.")

    urls: set[str] = set()
    for source in sources:
        categories = source.get("categories") if isinstance(source, dict) else None
        if not isinstance(categories, list):
            raise EndpointDiscoveryError("Invalid categories in catalog.json.")
        for category in categories:
            if not isinstance(category, dict) or category.get("slug") != slug:
                continue
            url = category.get("file")
            if not isinstance(url, str) or not url:
                raise EndpointDiscoveryError("Missing category file in catalog.json.")
            urls.add(url)

    if len(urls) != 1:
        raise EndpointDiscoveryError("Missing or ambiguous category in catalog.json.")
    url = urls.pop()
    if url != f"{_BASE}products/{slug}.json":
        raise DisallowedEndpointError("Disallowed category endpoint in catalog.json.")
    return url


class UnspecialtyCollector:
    """Collect resources in order using a caller-owned synchronous client."""

    def __init__(self, client: httpx2.Client) -> None:
        self._client = client

    @property
    def scope(self) -> tuple[str, ...]:
        """Category slugs in collection order, excluding the mandatory catalog."""
        return tuple(dict.fromkeys(_CATEGORIES))

    def collect(self) -> Iterator[CollectedResource]:
        """Yield the catalog first, then each category in scope once."""
        resource, catalog = self._fetch(_BASE + "catalog.json")
        yield resource
        for slug in self.scope:
            url = _discover(catalog, slug)
            detail, _ = self._fetch(url)
            yield detail

    def _fetch(self, url: str) -> tuple[CollectedResource, dict[str, object]]:
        name = url.removeprefix(_BASE)
        # A standalone request avoids merging client-level cookies, headers and params.
        request = httpx2.Request(
            "GET",
            url,
            headers={"Accept-Encoding": "identity"},
            extensions={"timeout": httpx2.Timeout(10).as_dict()},
        )
        try:
            response = self._client.send(request, auth=None, follow_redirects=False)
        except httpx2.TimeoutException:
            raise CollectionTimeoutError(f"Request timed out for {name}.") from None
        except (httpx2.RequestError, httpx2.InvalidURL):
            raise CollectionConnectionError(f"Request failed for {name}.") from None

        received_at = datetime.now(UTC)
        if not response.is_success:
            raise CollectionHTTPError(f"HTTP {response.status_code} for {name}.")

        data, generated_at = _parse(response.content, name)
        resource = CollectedResource(
            name=name,
            content=response.content,
            request_url=url,
            received_at=received_at,
            generated_at=generated_at,
            status_code=response.status_code,
            content_type=response.headers.get("content-type"),
            etag=response.headers.get("etag"),
        )
        return resource, data
