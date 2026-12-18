"""Discover every listing page and archive one storefront observation per product."""

import re
from collections.abc import Iterator

from bs4 import BeautifulSoup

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
from ..listing import Page, soup
from .storefront import DETAIL, observe
from .storefront import valid_detail as valid_detail

ALL = "https://unspecialty.com/product/all_beans.html?cate_no=85"
UNS_DETAIL = DETAIL
MAX_PAGES = 100


def valid_image(image: Payload) -> bool:
    """Reject HTML placeholders and visibly truncated image containers."""
    body = image.body
    match image.media_type.partition(";")[0].strip().lower():
        case "image/jpeg":
            return body.startswith(b"\xff\xd8\xff") and body.endswith(b"\xff\xd9")
        case "image/png":
            return body.startswith(b"\x89PNG\r\n\x1a\n") and body.endswith(
                b"IEND\xaeB\x60\x82"
            )
        case "image/gif":
            return body.startswith((b"GIF87a", b"GIF89a")) and body.endswith(b";")
        case "image/webp":
            return (
                body.startswith(b"RIFF")
                and body[8:12] == b"WEBP"
                and int.from_bytes(body[4:8], "little") == len(body) - 8
            )
        case _:
            return False


def allowed(url: str) -> bool:
    return bool(
        re.fullmatch(re.escape(ALL) + r"(&page=[1-9]\d*)?", url)
        or re.fullmatch(re.escape(DETAIL) + r"[1-9]\d*", url)
        or re.fullmatch(
            r"https://unspecialty\.com/web/upload/NNEditor/\d+/[\w%.-]+\.(?:jpe?g|png|webp|gif)",
            url,
            re.I,
        )
    )


def beans(doc: BeautifulSoup) -> Page:
    roots = doc.select("#product-data-source")
    if len(roots) != 1:
        raise ValueError("missing or ambiguous list")
    root = roots[0]
    products: dict[str, str | None] = {}
    for item in root.select(".hidden-product-item"):
        numbers = item.select(".pno")
        if len(numbers) != 1:
            raise ValueError("missing or ambiguous number")
        ref = numbers[0].get_text(strip=True)
        if not re.fullmatch(r"[1-9][0-9]*", ref):
            raise ValueError("invalid number")
        products[ref] = None
    if not products and (
        root.find()
        or root.get_text(strip=True)
        or not doc.select_one('[data-island="all-beans-page"]')
    ):
        raise ValueError("unrecognized empty page")
    return Page(products, None, [])


def collect(access: Access, scope: Scope) -> Iterator[Event]:
    products: dict[str, str] = {}
    issues: list[str] = []
    for index in range(1, MAX_PAGES + 1):
        key = f"page:{index}"
        yield Discovered(
            key, "listing", str(index), (f"page:{index - 1}",) if index > 1 else ()
        )
        try:
            payload = access.get(ALL if index == 1 else f"{ALL}&page={index}")
        except AccessError as exc:
            yield Failed(key, exc.code, exc.attempts)
            issues.append("listing-unavailable")
            break
        try:
            page = beans(soup(payload))
        except ValueError:
            yield Failed(key, "invalid-listing", payload.attempts)
            issues.append("invalid-listing")
            break
        yield Captured(key, payload)
        if not page.products:
            if index == 1:
                issues.append("empty-first-page")
            break
        if products.keys() >= page.products.keys():
            issues.append("repeated-page")
            break
        for ref in page.products:
            products.setdefault(ref, key)
    else:
        issues.append("page-limit")

    images: dict[str, list[str]] = {}
    for pos, (ref, parent) in enumerate(products.items()):
        yield Discovered(ref, "product", ref, (parent,))
        if scope.limit is not None and pos >= scope.limit:
            yield Excluded(ref, "sample-limit")
            continue
        result = observe(access, ref)
        if isinstance(result, Failed):
            yield result
            if result.reason in (
                "browser-extra-missing",
                "browser-launch-failed",
                "host-stopped",
            ):
                issues.append(result.reason)
                break
            continue
        yield Captured(ref, result.detail)
        for i, offer in enumerate(result.offers, 1):
            key = f"offer:{ref}:{i}"
            yield Discovered(key, "offer", ref, (ref,))
            yield Captured(key, offer)
        if result.offer_error or not result.offers:
            key = f"offer:{ref}:error"
            yield Discovered(key, "offer", ref, (ref,))
            yield Failed(key, result.offer_error or "missing-offers")
        for url in result.images:
            images.setdefault(url, []).append(ref)

    for i, (url, parents) in enumerate(images.items(), 1):
        key = f"image:{i}"
        yield Discovered(key, "image", url, tuple(parents))
        try:
            image = access.get(url)
        except AccessError as exc:
            yield Failed(key, exc.code, exc.attempts)
            continue
        if not valid_image(image):
            yield Failed(key, "invalid-image", image.attempts)
            continue
        yield Captured(key, image)
    yield Finished(
        Discovery(closed=not issues, basis=scope.range, observed=len(products)),
        tuple(issues),
    )


SOURCE = Source(collect, allowed, "numbered-pages", version="2.1")
