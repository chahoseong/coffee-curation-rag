"""Unspecialty product DOM, core bean card, and user-visible offers."""

import json
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from ...access import Access, AccessError
from ...access.browser import browser_page, load
from ...models import Attempt, Failed, Payload, now

if TYPE_CHECKING:
    from playwright.sync_api import Page

DETAIL = "https://unspecialty.com/product/detail.html?product_no="
METADATA = "https://bean-metadata.dev-a86.workers.dev/v1/public/beans/"
CARD = '#prdDetail > [data-island="bean-description"]'
CONTENT = "#prdDetail [data-uns-product-detail]"
OPTIONS = 'select[id^="product_option"]:visible'
SOLD = ".xans-product-action .sub_sold:visible"


@dataclass
class Product:
    detail: Payload
    images: list[str]
    offers: list[Payload] = field(default_factory=list)
    offer_error: str | None = None


def valid_detail(doc: BeautifulSoup, ref: str) -> bool:
    canonical = doc.select('link[rel="canonical"]')
    roots = doc.select("#prdDetail")
    cards = doc.select(CARD)
    return (
        len(canonical) == len(roots) == len(cards) == 1
        and bool(
            re.fullmatch(
                r"https://unspecialty\.com/product/[^/]+/" + re.escape(ref) + "/",
                str(canonical[0].get("href")),
            )
        )
        and cards[0].get("data-product-no") == ref
        and all(
            e.get("data-product-no") == ref
            for e in doc.select(
                "#prdDetail > [data-island][data-product-no], #prdDetail[data-product-no]"
            )
        )
    )


def check_card(doc: BeautifulSoup, body: bytes, ref: str) -> None:
    """Check response identity and the storefront's final rendering state."""
    try:
        data = json.loads(body)
    except ValueError as exc:
        raise AccessError("invalid-bean-response") from exc
    if (
        not isinstance(data, dict)
        or type(data.get("productNo")) is not int
        or data["productNo"] != int(ref)
    ):
        raise AccessError("bean-identity")

    card = doc.select_one(CARD)
    if card is None:
        raise AccessError("missing-bean-card")
    state = card.get("data-bean-description")
    # Filter-only and unregistered products both finish with "none".
    if state == "none":
        return
    if state != "api" or not card.get_text(strip=True):
        raise AccessError("bean-render-failed")


def attachments(doc: BeautifulSoup, url: str) -> list[str]:
    urls: dict[str, None] = {}
    # The storefront moves label attachments out of the authored block on load.
    for img in doc.select(
        f"{CONTENT} img, #prdDetail [data-uns-korean-label-slot] img"
    ):
        if img.get("data-uns-thumb") == "auto":
            continue
        src = img.get("ec-data-src") or img.get("data-src") or img.get("src")
        if not isinstance(src, str) or not src.strip() or src.startswith("data:"):
            raise AccessError("unresolved-image")
        urls[urljoin(url, src)] = None
    return list(urls)


def dom(html: str, url: str, **info: str) -> Payload:
    return Payload(
        html.encode(),
        "text/html; charset=utf-8",
        {"url": url, **info},
        representation="rendered-dom",
        access="browser",
    )


def render(page: "Page", access: Access, ref: str) -> Product:
    url = DETAIL + ref
    with page.expect_response(METADATA + ref, timeout=18000) as pending:
        load(page, url, access)
        if not valid_detail(BeautifulSoup(page.content(), "html.parser"), ref):
            raise AccessError("product-identity")
    response = pending.value
    if response.status != 200:
        raise AccessError("bean-http-" + str(response.status))
    page.wait_for_load_state("load", timeout=15000)
    page.locator("#prdDetail").scroll_into_view_if_needed()
    page.locator(f"{CARD}[data-bean-description]").wait_for(
        state="attached", timeout=6000
    )
    page.locator(f"{SOLD}, #actionCart:visible, #actionBuy:visible").first.wait_for(
        timeout=6000
    )
    html = page.locator(
        'link[rel="canonical"], .headingArea h2, .infoArea h2, #span_product_price_text, '
        'select[id^="product_option"], #prdDetail'
    ).evaluate_all("els=>els.map(e=>e.outerHTML).join('\\n')")
    doc = BeautifulSoup(html, "html.parser")
    if page.url != url or not valid_detail(doc, ref):
        raise AccessError("product-identity")
    check_card(doc, response.body(), ref)
    images = attachments(doc, url)
    if not images and not any(
        e.get_text(strip=True) for e in doc.select(CONTENT + ", " + CARD)
    ):
        raise AccessError("missing-product-content")
    return Product(dom(html, url, product_no=ref), images)


def offers(page: "Page", access: Access, ref: str, product: Product) -> None:
    url = DETAIL + ref
    sold = page.locator(SOLD)
    if sold.count() and "품절" in sold.first.inner_text():
        product.offers.append(
            dom(
                sold.first.evaluate("e=>e.outerHTML"),
                url,
                status=sold.first.inner_text(),
            )
        )
        return
    menus = page.locator(OPTIONS)
    if not menus.count():
        if page.locator('select[id^="product_option"]').count():
            raise AccessError("hidden-options")
        price = page.locator("#span_product_price_text:visible")
        if price.count() != 1 or not price.inner_text().strip():
            raise AccessError("missing-price")
        product.offers.append(
            dom(price.evaluate("e=>e.outerHTML"), url, price=price.inner_text())
        )
        return
    if menus.count() != 1:
        raise AccessError("unsupported-option-axis")
    choices = menus.locator("option").evaluate_all("""els=>els.filter(e=>e.value && !e.value.startsWith('*'))
        .map(e=>[e.value,e.text.trim(),e.disabled,e.outerHTML])""")
    if (
        not choices
        or len({c[0] for c in choices}) != len(choices)
        or len({c[1] for c in choices}) != len(choices)
    ):
        raise AccessError("invalid-options")
    for value, label, disabled, html in choices:
        if "품절" in label:
            product.offers.append(dom(html, url, option=label, status="품절"))
            continue
        if disabled or not label:
            raise AccessError("unavailable-option")
        with access.slot(url):
            menus.select_option(value=value, timeout=4500)
        rows = page.locator(
            f'#totalProducts tr.option_product[target-key="{ref}"]:visible'
        )
        row = rows.filter(
            has=page.locator("p.product span").filter(
                has_text=re.compile("^" + re.escape(label) + "$")
            )
        )
        price = row.locator(f'.ec-front-product-item-price[product-no="{ref}"]:visible')
        price.wait_for(timeout=5000)
        amount = price.inner_text().strip()
        if page.url != url or not amount:
            raise AccessError("invalid-offer")
        product.offers.append(
            dom(row.evaluate("e=>e.outerHTML"), url, option=label, price=amount)
        )


def observe(access: Access, ref: str) -> Product | Failed:
    attempts: list[Attempt] = []
    previous: Product | None = None
    for n in (1, 2):
        started = now()
        result: Product | None = None
        try:
            with browser_page(access, DETAIL + ref) as page:
                result = render(page, access, ref)
                offers(page, access, ref, result)
        except AccessError as exc:
            attempts.append(Attempt(n=n, at=started, result=exc.code))
            if n == 1 and (
                exc.code.startswith(("browser-Timeout", "bean-http-5"))
                or exc.code in ("browser-navigation", "browser-Error")
            ):
                previous = result
                continue
            if result is None:
                result = previous
            if result is None:
                return Failed(ref, exc.code, attempts)
            result.offer_error = exc.code
        else:
            attempts.append(Attempt(n=n, at=started, result="observed"))
        result.detail.attempts = attempts
        return result
    raise AssertionError("unreachable")
