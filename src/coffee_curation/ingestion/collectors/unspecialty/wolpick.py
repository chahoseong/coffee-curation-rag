"""Collect open price lists and check counts per shared detail file."""

import json
import re
from collections import Counter
from collections.abc import Iterator
from datetime import datetime
from typing import Any

from ...access import Access, AccessError
from ...contracts import Source
from ...models import (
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

BASE = "https://api.unspecialty.com/ai/"
CATALOG = BASE + "catalog.json"
GROUPS = {"single-origin", "special-single", "blend", "unspecialty-blend", "easy"}


def allowed(url: str) -> bool:
    return url == CATALOG or url in {f"{BASE}products/{slug}.json" for slug in GROUPS}


def decode(p: Payload) -> dict[str, Any]:
    if p.media_type.split(";")[0].strip() != "application/json":
        raise ValueError("unexpected type")
    data = json.loads(p.body)
    if not isinstance(data, dict):
        raise ValueError("invalid JSON root")
    if data.get("generatedAt"):
        p.generated_at = datetime.fromisoformat(data["generatedAt"])
        if not p.generated_at.tzinfo:
            raise ValueError("missing timezone")
    return data


def catalog(p: Payload) -> tuple[Counter[str], set[str], set[str]]:
    sources = decode(p)["sources"]
    if not isinstance(sources, list):
        raise ValueError("invalid sources")
    files: Counter[str] = Counter()
    excluded: set[str] = set()
    issues: set[str] = set()
    for source in sources:
        no = source["productNo"]
        if (
            not isinstance(source["products"], list)
            or not isinstance(source["categories"], list)
            or type(no) is not int
        ):
            raise ValueError("invalid price list")
        counts = Counter(row["category"] for row in source["products"])
        covered: set[str] = set()
        for cat in source["categories"]:
            slug = cat["slug"]
            if (
                not isinstance(slug, str)
                or not re.fullmatch("[a-z0-9-]+", slug)
                or slug in covered
            ):
                raise ValueError("invalid category")
            covered.add(slug)
            if slug not in GROUPS:
                excluded.add(f"{no}/{slug}")
                if slug != "goods" and not slug.startswith(("gyulmedal-", "opepper-")):
                    issues.add("unclassified-category")
                continue
            url = cat["file"]
            if url != f"{BASE}products/{slug}.json":
                issues.add("unknown-detail-address")
                continue
            count = cat["count"]
            if type(count) is not int or count < 0:
                raise ValueError("invalid category count")
            if count != counts[slug]:
                issues.add("catalog-count")
            # The same category file can serve several open price lists.
            files[url] += count
        if counts.keys() - covered:
            issues.add("missing-category")
    return files, excluded, issues


def collect(access: Access, scope: Scope) -> Iterator[Event]:
    yield Discovered("catalog", "catalog", "open")
    try:
        root = access.get(CATALOG)
    except AccessError as e:
        yield Failed("catalog", e.code, e.attempts)
        return
    try:
        files, excluded, issues = catalog(root)
    except (TypeError, ValueError, KeyError, AttributeError):
        yield Failed("catalog", "invalid-catalog", root.attempts)
        return
    yield Captured("catalog", root)
    for ref in sorted(excluded):
        key = f"skip:{ref}"
        yield Discovered(key, "category", ref, ("catalog",))
        yield Excluded(key, "outside-coffee-scope")
    for url in files:
        yield Discovered(
            url.split("/")[-1], "category", url.split("/")[-1], ("catalog",)
        )
    observed = 0
    for url, expected in files.items():
        key = url.split("/")[-1]
        try:
            p = access.get(url)
        except AccessError as e:
            yield Failed(key, e.code, e.attempts)
            continue
        try:
            products = decode(p)["products"]
            if not isinstance(products, list) or not all(
                isinstance(row, dict) for row in products
            ):
                raise ValueError("invalid products")
            observed += len(products)
            problem = "catalog-mismatch" if len(products) != expected else None
        except (TypeError, ValueError, KeyError, AttributeError):
            yield Failed(key, "invalid-detail", p.attempts)
            continue
        yield Captured(key, p, problem)
    reported = files.total()
    yield Finished(
        Discovery(
            closed=not issues and observed == reported,
            basis="open-price-lists",
            reported=reported,
            observed=observed,
        ),
        tuple(sorted(issues)),
    )


SOURCE = Source(collect, allowed, "open-price-lists", version="1.2", sampleable=False)
