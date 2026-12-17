"""Isolated browser sessions for collectors that need a live document."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING

from .http import Access, AccessError

if TYPE_CHECKING:
    from playwright.sync_api import Page


def load(page: "Page", url: str, access: Access) -> None:
    with access.slot(url):
        response = page.goto(url, wait_until="domcontentloaded")
        if not response or response.status != 200 or page.url != url:
            if response and response.status in (401, 403, 429):
                access.budget.stopped.add(access.check(url))
            raise AccessError("browser-navigation")


@contextmanager
def open_page(access: Access, url: str) -> Iterator["Page"]:
    access.check(url)
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise AccessError("browser-extra-missing") from exc
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True)
            try:
                page = browser.new_page(service_workers="block")
                page.set_default_timeout(30000)
                page.route(
                    "**/*",
                    lambda route: (
                        route.abort()
                        if (
                            route.request.resource_type in ("image", "media", "font")
                            or (
                                route.request.is_navigation_request()
                                and route.request.url != url
                            )
                        )
                        else route.continue_()
                    ),
                )
                load(page, url, access)
                yield page
            finally:
                browser.close()
    except AccessError:
        raise
    except Exception as exc:
        raise AccessError("browser-" + type(exc).__name__) from exc
