from bs4 import BeautifulSoup

from coffee_curation.ingestion.collectors.bean_brothers import shop


def doc(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")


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
