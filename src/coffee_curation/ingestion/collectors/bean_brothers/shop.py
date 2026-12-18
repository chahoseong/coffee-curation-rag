"""Bean Brothers coffee category and dynamic size/grind offers."""

import re
from collections.abc import Iterator
from typing import TYPE_CHECKING
from urllib.parse import parse_qs, urlsplit

from bs4 import BeautifulSoup

from ...access import Access, AccessError
from ...access.browser import load, open_page
from ...contracts import Source
from ...models import Attempt, Captured, Discovered, Event, Failed, Payload, Scope, now
from ..listing import Observation, Page, pages, web_collect

if TYPE_CHECKING:
    from playwright.sync_api import Page as BrowserPage

BB = "https://www.beanbrothers.co.kr/goods/"
SHOP = BB + "goods_list.php?cateCd=007001&pageNum=18&sort=date"
BB_DETAIL = BB + "goods_view.php?goodsNo="


def allowed(url: str) -> bool:
    return bool(
        re.fullmatch(re.escape(SHOP) + r"(&page=[1-9]\d*)?", url)
        or re.fullmatch(re.escape(BB_DETAIL) + r"[1-9]\d*", url)
    )


def shop(doc: BeautifulSoup) -> Page:
    match = re.search(r"상품\s*([\d,]+)\s*개", doc.get_text(" ", strip=True))
    if not match:
        raise ValueError("missing reported count")
    total = int(match[1].replace(",", ""))
    result: dict[str, str | None] = {}
    for item in doc.select("li.goods_list_item"):
        link = item.select_one('.item_tit_box a[href*="goods_view"]')
        if not link:
            # The list can end in an empty layout cell. A missing real card
            # still trips the pre-filter total check across all pages.
            continue
        q = parse_qs(urlsplit(str(link["href"])).query)
        ref = q["goodsNo"][0]
        if not re.fullmatch("[1-9][0-9]*", ref):
            raise ValueError("invalid number")
        title = link.select_one(".item_name")
        name = title.get_text(" ", strip=True) if title else ""
        if not name:
            raise ValueError("missing name")
        result[ref] = "set" if re.search(r"세트|\d+\s*종|드립백", name) else None
    if total and not result:
        raise ValueError("empty or changed listing")
    return Page(result, total, pages(doc, SHOP, "cateCd"))


def valid_detail(doc: BeautifulSoup, ref: str) -> bool:
    canonical = doc.select_one("link[rel=canonical]")
    body = doc.select_one("#detail .detail_explain_box")
    return bool(
        canonical
        and canonical.get("href") == BB_DETAIL + ref
        and doc.select_one(".item_detail_tit")
        and body
        and body.get_text(strip=True)
    )


def selected_amount(text: str, grind: str) -> str:
    # A surcharge in parentheses is not the price of the selected row.
    amount = re.search(r"([\d,]+)\s*원", re.sub(r"\([^)]*원\)", "", text))
    if not amount or not grind.strip() or grind.split(":")[0].strip() not in text:
        raise AccessError("missing-option-result")
    return amount[1]


def options(
    page: "BrowserPage", access: Access, url: str, ref: str, first: str
) -> Iterator[Event]:
    # Use the site's visible option controls, and capture only the selected offer.
    sizes = page.locator(
        'select[name="optionNo_0"] option[value]:not([value=""])'
    ).all_text_contents()
    if not sizes:
        raise AccessError("missing-sizes")
    index = 0
    for raw_size in sizes:
        size = raw_size.strip()
        grind_index = 0
        count = 1
        while grind_index < count:
            key = first if index == 0 else f"{first}:{index}"
            if index:
                yield Discovered(key, "option-dom", ref, (ref,))
            step = "load"
            try:
                if not re.fullmatch(r"\d+\s*(?:kg|g)", size, re.I):
                    raise AccessError("unsupported-option-axis")
                if index:
                    load(page, url, access)
                started = now()
                step = "size-menu"
                controls = page.locator(".chosen-container").filter(visible=True)
                with access.slot(url):
                    controls.nth(0).locator(".chosen-single").click()
                    step = "select-size"
                    controls.nth(0).locator(".chosen-results").get_by_text(
                        size, exact=True
                    ).click()
                grind = page.locator('select[name="optionNo_1"]:enabled')
                items = grind.locator('option[value]:not([value=""])')
                step = "grind-list"
                items.first.wait_for(state="attached", timeout=10000)
                count = items.count()
                item = items.nth(grind_index)
                label = (item.text_content() or "").strip()
                soldout = "품절" in label
                amount = None
                if soldout:
                    dom = item.evaluate("el => el.outerHTML")
                else:
                    with access.slot(url):
                        step = "select-grind"
                        value = item.get_attribute("value")
                        if not value or item.is_disabled():
                            raise AccessError("unavailable-option")
                        # Chosen decorates this native select. Select only an
                        # enabled value and fire the normal change event.
                        grind.select_option(value=value, force=True)
                        step = "selected-row"
                        row = (
                            page.locator(".item_choice_list tr")
                            .filter(has_text=size)
                            .last
                        )
                        row.wait_for()
                    amount = selected_amount(row.inner_text(), label)
                    dom = row.evaluate("el => el.outerHTML")
                if page.url != url or not isinstance(dom, str):
                    raise AccessError("unexpected-page")
                yield Captured(
                    key,
                    Payload(
                        dom.encode(),
                        "text/html; charset=utf-8",
                        {
                            "url": url,
                            "size": size,
                            "grind": label,
                            "quantity": 1,
                            "amount_display": amount,
                            "soldout": soldout,
                        },
                        [Attempt(n=1, at=started, result="observed")],
                        "rendered-dom",
                        "browser",
                    ),
                )
            except Exception as e:
                yield Failed(
                    key,
                    e.code
                    if isinstance(e, AccessError)
                    else "option-" + step + "-" + type(e).__name__,
                )
                return
            index += 1
            grind_index += 1


def option_dom(access: Access, url: str, ref: str, key: str) -> Iterator[Event]:
    with open_page(access, url) as page:
        yield from options(page, access, url, ref, key)


OBSERVATIONS: dict[str, Observation] = {"option-dom": option_dom}


def collect(access: Access, scope: Scope) -> Iterator[Event]:
    return web_collect(
        access,
        scope,
        start=SHOP,
        parse=shop,
        prefix=BB_DETAIL,
        valid_detail=valid_detail,
        observations=OBSERVATIONS,
    )


SOURCE = Source(collect, allowed, "category-count", tuple(OBSERVATIONS), version="1.1")
