"""Whole-bean listings, HTML details and optional product tool results."""

import json
import re
from collections.abc import Iterator

from bs4 import BeautifulSoup

from ...access import Access
from ...access.browser import open_page
from ...access.webmcp import invoke
from ...contracts import Source
from ...models import Captured, Event, Scope
from ..listing import Observation, Page, pages, web_collect

UNS = "https://unspecialty.com/product/"
ALL = UNS + "all_beans.html?cate_no=85"
UNS_DETAIL = UNS + "detail.html?product_no="


def allowed(url: str) -> bool:
    return bool(
        re.fullmatch(re.escape(ALL) + r"(&page=[1-9]\d*)?", url)
        or re.fullmatch(re.escape(UNS_DETAIL) + r"[1-9]\d*", url)
    )


def beans(doc: BeautifulSoup) -> Page:
    result: dict[str, str | None] = {}
    for item in doc.select("#product-data-source .hidden-product-item"):
        number = item.select_one(".pno")
        summary = item.select_one(".psummary")
        if not number or not summary:
            raise ValueError("incomplete item")
        ref = number.get_text(strip=True)
        if not re.fullmatch("[1-9][0-9]*", ref):
            raise ValueError("invalid number")
        raw = summary.get_text(strip=True)
        if not raw.startswith("U:") or not raw.endswith(":U"):
            raise ValueError("missing summary")
        group = json.loads(raw[2:-2])["group"]
        result[ref] = (
            None
            if group in {"single", "blend", "unspecialty-blend"}
            else ("non-coffee" if group == "-" else "unknown-group")
        )
    if not result:
        raise ValueError("empty or changed listing")
    issues = ("unknown-group",) if "unknown-group" in result.values() else ()
    return Page(result, None, pages(doc, ALL, "cate_no"), issues)


def valid_detail(doc: BeautifulSoup, ref: str) -> bool:
    body = doc.select_one("#prdDetail")
    return bool(
        doc.select_one(f'[data-product-no="{ref}"]')
        and body
        and body.get_text(strip=True)
    )


def validate_tool(body: bytes, ref: str) -> str | None:
    try:
        result = json.loads(body)
        blocks = result["content"]
        if result.get("isError") or not isinstance(blocks, list) or not blocks:
            return "tool-error"
        data = json.loads(blocks[0]["text"])
        if data["product_no"] != int(ref):
            return "tool-identity"
        variants = data["variants_simple"]
        codes = {v["variant_code"] for v in variants}
        if (
            len(blocks) != 1
            or data.get("variants_truncated") is not False
            or len(codes) != len(variants)
            or len(codes) != data["variants_total"]
            or not all(codes)
        ):
            return "incomplete-variants"
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        return "invalid-tool-result"
    return None


def webmcp(access: Access, url: str, ref: str, key: str) -> Iterator[Event]:
    with open_page(access, url) as page:
        payload = invoke(
            page,
            access,
            url,
            name="search-products-detail",
            args={"product_no": int(ref), "navigate": False, "variants_verbose": True},
            types={
                "product_no": "integer",
                "navigate": "boolean",
                "variants_verbose": "boolean",
            },
            required=["product_no"],
        )
    yield Captured(key, payload, validate_tool(payload.body, ref))


OBSERVATIONS: dict[str, Observation] = {"webmcp": webmcp}


def collect(access: Access, scope: Scope) -> Iterator[Event]:
    return web_collect(
        access,
        scope,
        start=ALL,
        parse=beans,
        prefix=UNS_DETAIL,
        valid_detail=valid_detail,
        observations=OBSERVATIONS,
    )


SOURCE = Source(collect, allowed, "listing-links", tuple(OBSERVATIONS))
