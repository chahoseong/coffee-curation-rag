import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Never

import httpx2

from coffee_curation.ingestion.unspecialty.errors import CollectionError

_BASE_URL = "https://api.unspecialty.com/ai/"
_CATALOG_URL = _BASE_URL + "catalog.json"
_DETAIL_URL = re.compile(rf"{re.escape(_BASE_URL)}products/[\w~-]+(?:\.[\w~-]+)*\.json")


@dataclass(frozen=True)
class UnspecialtyApiData:
    path: str
    content: bytes
    source_url: str
    collected_at: datetime


class UnspecialtyApiCollector:
    def collect(self) -> Iterator[UnspecialtyApiData]:
        """Yield the catalog, then each distinct detail file in catalog order."""
        with httpx2.Client(follow_redirects=False) as client:
            catalog = _fetch(client, _CATALOG_URL)
            document = _parse_json(catalog)
            yield catalog

            for url in _detail_urls(document):
                detail = _fetch(client, url)
                _parse_json(detail)
                yield detail


def _fetch(client: httpx2.Client, url: str) -> UnspecialtyApiData:
    try:
        response = client.get(url)
    except (httpx2.HTTPError, httpx2.InvalidURL) as error:
        raise CollectionError(f"{url} - {type(error).__name__}: {error}") from error

    collected_at = datetime.now(UTC)
    if response.status_code != 200:
        raise CollectionError(
            f"{url} - HTTP {response.status_code} {response.reason_phrase}"
        )

    return UnspecialtyApiData(
        path=url.removeprefix(_BASE_URL),
        content=response.content,
        source_url=url,
        collected_at=collected_at,
    )


def _reject_nonstandard_number(value: str) -> Never:
    raise ValueError(f"non-standard number {value}")


def _parse_json(data: UnspecialtyApiData) -> object:
    try:
        return json.loads(data.content, parse_constant=_reject_nonstandard_number)
    except (ValueError, RecursionError) as error:
        raise CollectionError(f"{data.source_url} - invalid JSON: {error}") from error


def _detail_urls(catalog: object) -> Iterator[str]:
    sources = catalog.get("sources") if isinstance(catalog, dict) else None
    if not isinstance(sources, list):
        raise CollectionError(f"{_CATALOG_URL} - expected an array at sources")

    seen: set[str] = set()
    for i, source in enumerate(sources):
        location = f"sources[{i}].categories"
        categories = source.get("categories") if isinstance(source, dict) else None
        if not isinstance(categories, list):
            raise CollectionError(f"{_CATALOG_URL} - expected an array at {location}")

        for j, category in enumerate(categories):
            url = category.get("file") if isinstance(category, dict) else None
            if not isinstance(url, str) or not _DETAIL_URL.fullmatch(url):
                raise CollectionError(
                    f"{_CATALOG_URL} - invalid detail URL at {location}[{j}].file"
                )
            if url not in seen:
                seen.add(url)
                yield url
