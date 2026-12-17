"""Web listings and product identity checks. No taste or price normalization."""

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from urllib.parse import parse_qs, urljoin, urlsplit

from bs4 import BeautifulSoup

from ..access import Access, AccessError
from ..models import (
    Captured,
    Discovered,
    Discovery,
    Event,
    Excluded,
    Failed,
    Finished,
    Payload,
    Scope,
)


def soup(p: Payload) -> BeautifulSoup:
    if p.media_type.split(";")[0].strip() != "text/html":
        raise ValueError("unexpected type")
    return BeautifulSoup(p.body.decode("utf-8"), "html.parser")


@dataclass
class Page:
    products: dict[str, str | None]
    total: int | None
    following: list[str]
    issues: tuple[str, ...] = ()


def pages(doc: BeautifulSoup, start: str, category: str) -> list[str]:
    current = urlsplit(start)
    expected = parse_qs(current.query)[category]
    result = []
    for link in doc.select('a[href*="page="]'):
        parsed = urlsplit(urljoin(start, str(link.get("href"))))
        q = parse_qs(parsed.query)
        page = q.get("page", [""])[0]
        if (
            parsed.netloc == current.netloc
            and parsed.path == current.path
            and q.get(category, expected) == expected
            and re.fullmatch("[1-9][0-9]*", page)
        ):
            result.append(start if page == "1" else f"{start}&page={page}")
    return result


type Observation = Callable[[Access, str, str, str], Iterator[Event]]


def web_collect(
    access: Access,
    scope: Scope,
    *,
    start: str,
    parse: Callable[[BeautifulSoup], Page],
    prefix: str,
    valid_detail: Callable[[BeautifulSoup, str], bool],
    observations: dict[str, Observation],
) -> Iterator[Event]:
    queue = [start]
    products: dict[str, tuple[str | None, str]] = {}
    issues: set[str] = set()
    total = None
    for index, url in enumerate(queue):
        key = f"page:{index + 1}"
        yield Discovered(key, "listing", str(index + 1), ("page:1",) if index else ())
        try:
            p = access.get(url)
        except AccessError as e:
            yield Failed(key, e.code, e.attempts)
            issues.add("listing-unavailable")
            continue
        try:
            page = parse(soup(p))
        except (TypeError, ValueError, KeyError, IndexError):
            yield Failed(key, "invalid-listing", p.attempts)
            issues.add("invalid-listing")
            continue
        yield Captured(key, p)
        if index and total != page.total:
            issues.add("total-changed")
        issues.update(page.issues)
        total = page.total
        for ref, reason in page.products.items():
            products.setdefault(ref, (reason, key))
        for link in page.following:
            if link not in queue:
                if len(queue) >= 100:
                    issues.add("page-limit")
                else:
                    queue.append(link)
        if index and not any(parent == key for _, parent in products.values()):
            issues.add("repeated-page")
            break
    if total not in (None, len(products)):
        issues.add("listing-count")
    selected: list[str] = []
    for ref, (reason, parent) in products.items():
        yield Discovered(ref, "product", ref, (parent,))
        if reason or scope.limit is not None and len(selected) >= scope.limit:
            yield Excluded(ref, reason or "sample-limit")
        else:
            selected.append(ref)
    for ref in selected:
        detail = prefix + ref
        try:
            p = access.get(detail)
        except AccessError as e:
            yield Failed(ref, e.code, e.attempts)
            continue
        try:
            valid = valid_detail(soup(p), ref)
        except ValueError:
            valid = False
        if not valid:
            yield Failed(ref, "invalid-product", p.attempts)
            continue
        yield Captured(ref, p)
        for feature in scope.features:
            key = f"{feature}:{ref}"
            yield Discovered(key, feature, ref, (ref,))
            try:
                yield from observations[feature](access, detail, ref, key)
            except AccessError as e:
                yield Failed(key, e.code, e.attempts)
    yield Finished(
        Discovery(
            closed=not issues,
            basis=scope.range,
            reported=total,
            observed=len(products),
        ),
        tuple(sorted(issues)),
    )
