import json
from contextlib import nullcontext
from pathlib import Path
from typing import TYPE_CHECKING

import httpx2
import pytest
from bs4 import BeautifulSoup

from coffee_curation.ingestion.access import Access, AccessError, HostBudget
from coffee_curation.ingestion.collectors.bean_brothers import shop
from coffee_curation.ingestion.collectors.unspecialty import all_beans as beans
from coffee_curation.ingestion.collectors.unspecialty import storefront
from coffee_curation.ingestion.models import Failed

if TYPE_CHECKING:
    from playwright.sync_api import Page


def doc(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")


def test_related_item_is_not_the_product() -> None:
    page = doc("""
    <link rel="canonical" href="https://unspecialty.com/product/coffee/999/">
    <div id="prdDetail"><div data-island="bean-description" data-product-no="999"></div>coffee</div>
    <div data-product-no="1184">related</div>""")
    assert not beans.valid_detail(page, "1184")
    assert beans.valid_detail(page, "999")
    canonical = page.select_one("link")
    assert canonical is not None
    canonical["href"] = "https://unspecialty.com/product/coffee/1184/"
    assert not beans.valid_detail(page, "1184")
    assert not beans.valid_detail(page, "999")


@pytest.mark.parametrize(
    "groups", [("single", "-"), ("-", "single"), ("single", "single")]
)
def test_listing_group_does_not_decide_collection(groups: tuple[str, str]) -> None:
    items = "".join(
        f'<li class="hidden-product-item"><span class="pno">1184</span>'
        f'<span class="psummary">U:{{"group":"{group}"}}:U</span></li>'
        for group in groups
    )
    result = beans.beans(doc(f'<div id="product-data-source">{items}</div>'))
    assert result.products == {"1184": None}
    assert not result.issues


def test_filter_only_product_name() -> None:
    page = doc("""
    상품 2개
    <li class="goods_list_item"><div class="item_tit_box"><a href="goods_view.php?goodsNo=1">
      <p class="item_name">블렌드 커피 3종 (각 200g x3)</p>
    </a></div></li>
    <li class="goods_list_item"><div class="item_tit_box"><a href="goods_view.php?goodsNo=2">
      <p class="item_name">블랙수트</p>
      <p class="item_name_explain">세트에도 포함된 원두</p>
    </a></div></li>""")
    assert shop.shop(page).products == {"1": "set", "2": None}


def test_card_uses_render_state_and_response_identity() -> None:
    page = doc("""
    <div id="prdDetail">
      <div data-island="bean-description" data-bean-description="none"></div>
    </div>""")
    for found, values in ((False, {}), (True, {"decaf": True})):
        body = json.dumps({"productNo": 776, "found": found, "values": values}).encode()
        storefront.check_card(page, body, "776")
        with pytest.raises(AccessError, match="identity"):
            storefront.check_card(page, body, "1184")
    with pytest.raises(AccessError, match="invalid-bean"):
        storefront.check_card(page, b"{", "776")

    card = page.select_one(storefront.CARD)
    assert card is not None
    card["data-bean-description"] = "api"
    card.string = "Rendered tasting notes"
    storefront.check_card(
        page, b'{"productNo":776,"values":{"headline":"original"}}', "776"
    )


@pytest.mark.parametrize("state", ["error", "api", "loading"])
def test_empty_card_is_not_a_completed_render(state: str) -> None:
    page = doc(f"""
    <div id="prdDetail">
      <div data-island="bean-description" data-bean-description="{state}"></div>
      <div data-uns-product-detail>Original description</div>
    </div>""")
    with pytest.raises(AccessError, match="bean-render-failed"):
        storefront.check_card(page, b'{"productNo":1184}', "1184")


def test_attachments_after_label_moves_and_lazy_load() -> None:
    page = doc("""
    <div id="prdDetail">
      <div data-uns-product-detail>
        <img data-uns-thumb="auto" src="/web/product/big/bag.jpg">
        <img class="uns-detail__thumb" ec-data-src="/web/upload/NNEditor/20260329/coffee.jpg" src="data:image/png;base64,stub">
        <img src="/web/upload/NNEditor/20260329/coffee.jpg">
      </div>
      <div data-uns-korean-label-slot><img src="/web/upload/NNEditor/20260329/label.png"></div>
      <div data-island="detail-coffee-tools"><img src="unrelated.jpg"></div>
    </div>""")
    urls = storefront.attachments(page, storefront.DETAIL + "776")
    assert urls == [
        "https://unspecialty.com/web/upload/NNEditor/20260329/coffee.jpg",
        "https://unspecialty.com/web/upload/NNEditor/20260329/label.png",
    ]
    assert all(beans.allowed(url) for url in urls)
    assert not beans.allowed(
        "https://example.invalid/web/upload/NNEditor/20260329/coffee.jpg"
    )


@pytest.mark.parametrize("recover", [True, False])
def test_retry_render_in_same_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, recover: bool
) -> None:
    attempts = []

    def render(page: "Page", access: Access, ref: str) -> storefront.Product:
        attempts.append(ref)
        if not recover or len(attempts) == 1:
            raise AccessError("browser-TimeoutError")
        return storefront.Product(
            storefront.dom("<div>coffee</div>", storefront.DETAIL + ref), []
        )

    monkeypatch.setattr(storefront, "browser_page", lambda *args: nullcontext(None))
    monkeypatch.setattr(storefront, "render", render)
    monkeypatch.setattr(storefront, "offers", lambda *args: None)
    with httpx2.Client() as client:
        result = storefront.observe(
            Access(client, HostBudget(tmp_path), beans.allowed), "776"
        )
    assert attempts == ["776", "776"]
    if recover:
        assert isinstance(result, storefront.Product)
        assert [a.result for a in result.detail.attempts] == [
            "browser-TimeoutError",
            "observed",
        ]
    else:
        assert isinstance(result, Failed) and len(result.attempts) == 2
