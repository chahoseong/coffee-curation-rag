# Unspecialty Data Source Analysis

| Property | Value |
| --- | --- |
| Website | [Unspecialty](https://unspecialty.com) |
| Last Investigated | 2026-12-18 |
| Data Sources | 월픽, 전체 원두 |
| Access Methods | HTTP API, HTML, 브라우저 렌더링, WebMCP |
| Research Methods | 공식 문서 검토, API 응답 비교, 쇼핑몰 HTML 분석, 브라우저에서 WebMCP 도구 호출 |
| Related Documents | [Data Source Selection](source-selection.md) |

## 1. Overview

**월픽에서는 같은 척도로 원두의 맛을 비교하고 로스터리의 선정 이유를 확인할 수 있고, 전체 원두 목록에서는 월픽 밖 로스터리의 원두와 배전 의도까지 비교할 수 있다.** 월픽으로 산미와 예산 조건을 먼저 좁힌 뒤 추천 이유를 설명하고, 전체 원두로 여러 로스터리의 디카페인 공정과 배전 의도를 보완하는 구성에 적합하다. 기본 표본은 2026-12-17(KST), 추가 조사는 12월 18일 기준이며, 응답의 생성 시각은 UTC로 표기한다.

### 1.1. Data Sources

| 데이터 소스 | 확인 범위 | 접근 경로 |
| --- | --- | --- |
| 월픽 | 열린 가격표 3개 중 커피 가격표 1개. 상품 68개 중 굿즈·기획상품 5개를 제외한 63개 | [AI Data Feeder](https://api.unspecialty.com/ai)의 카탈로그와 분류별 상세 JSON |
| 전체 원두 | 두 페이지의 상품 번호 357개, 상세 표본과 옵션 선택 결과 | [쇼핑몰 목록](https://unspecialty.com/product/all_beans.html?cate_no=85)과 렌더링된 상세, 본문 첨부 이미지 |

### 1.2. Key Constraints

- **상품 식별**: 월픽과 전체 원두는 상품 번호의 의미와 범위가 다르며, 같은 가격표 안에서도 시점이 바뀌면 상품 코드(`code`)가 재사용된다. 가격표와 분류로 커피 범위를 좁히고 코드와 함께 이름·로스터리·관찰 시점을 대조해야 한다.
- **지표·재고 해석**: 월픽 커피 63개에는 모두 동일 척도의 맛 지표가 있으나 전체 원두 상세는 최초 HTML에 지표가 없어도 화면에 나타날 수 있다. 지표 누락을 0점으로 해석하거나, 판매 경로가 다른 상품의 재고를 서로 대체할 수 없다.
- **응답 범위**: 카탈로그만으로 상세의 맛 지표와 옵션별 재고를 복원할 수 없으며, 싱글 50개의 추천 근거는 `detail.description`이 아니라 `detail.story`에 있다. WebMCP의 첫 블록만 읽으면 옵션 축약 안내가 누락될 수 있다.
- **시점 구분**: 같은 URL의 응답도 시점에 따라 달라진다. 제공자가 기록한 생성 시각(`generatedAt`), 실제 조회 시각, 분류별 예상·관찰 건수를 함께 기록해야 누락과 가격표 변경을 구별할 수 있다.
- **이용·보존 범위**: 정기 자동 수집, 원본·가공 데이터와 임베딩의 영속적 저장, 재배포 허용 범위는 공식 안내와 이용약관에서 확인되지 않았다.

## 2. Data Coverage

### 2.1. Product Information

월픽 싱글 50개(싱글 오리진·스페셜 싱글)는 모두 국가, 지역, 고도, 품종, 가공 방식과 로스팅 정보를 제공하며, 블렌드는 구성 원두와 배전 정보를 제공한다. 쇼핑몰 전체 원두 목록은 로스터리와 상품명으로 후보를 찾는 데 유용하며, 상세 페이지에서 농장 배경과 가공 정보를 더 확인할 수 있다.

### 2.2. Curation Information

월픽은 컵 노트 외에 산미·바디감·발효도 지표와 로스터리의 선정 이유를 제공한다. 예를 들어 로즈마 시드라는 60g 13,000원에 산미 3/5, 바디감 2/5, 발효도 1/5로 표시됐다. 싱글의 선정 이유와 블렌드의 설명은 서로 다른 필드에 있다.

전체 원두 상세에서는 상품마다 설명의 초점과 맛 지표 제공 여부가 달랐다.

| 표본 | 최초 응답에서 확인한 특성 | 추천에 기여하는 정보 |
| --- | --- | --- |
| [776 아이덴티티 커피랩](https://unspecialty.com/product/detail.html?product_no=776) | 200g 9,000원, 500g 20,000원. 산미 2/5, 바디감 3/5, 발효도 1/5 | 디카페인 공정과 배전 의도, 과일 산미와 견과류 풍미의 관계, 예산별 용량 옵션 |
| [1184 막스로스터스](https://unspecialty.com/product/detail.html?product_no=1184) | 100g 40,000원. 과테말라 게이샤, 무산소 내추럴. 동일 형식의 맛 지표 미확인 | 농장 배경과 향미 요약. 렌더링 후 산미 5/5, 바디감 1/5, 발효도 3/5 확인 |
| [408 클라리멘토 누베그리스](https://unspecialty.com/product/detail.html?product_no=408) | 목록 품절 표시, 상세 HTML은 HTTP 200. 블렌드 구성, 맛 지표와 설명이 남아 있음 | 해당 판매 경로의 품절 여부와 별개로 블렌드의 특성을 파악할 수 있다. |

### 2.3. Purchase Information

월픽에서는 용량별 판매가와 정상가, 상품 단위 판매 가능 여부, 옵션별 재고를 확인할 수 있다. 커피 63개 중 43개가 판매 가능으로 표시됐고 20개는 등록 상태였으나 판매 가능 표시가 꺼져 있었다.

12월 17일 전체 원두 목록 첫 페이지는 용량·가격과 품절 표시를 제공하며, 상품 번호 200개 중 44개에 품절 표시가 있었다. WebMCP는 옵션 코드와 선택 항목, 추가 금액, 진열·판매 여부를 제공했지만 수량 재고와 전체 시음 본문은 확인하지 못했다.

### 2.4. Data Source Relationships

**쇼핑몰 상품 번호 수, 월픽의 원두 수, 구매 옵션 수는 각각 다른 단위이므로 두 목록의 합계로 고유 원두 수를 알 수 없다.** 쇼핑몰의 [1148](https://unspecialty.com/product/detail.html?product_no=1148)은 여러 원두를 옵션으로 판매하는 월픽 가격표인 반면, [776](https://unspecialty.com/product/detail.html?product_no=776)은 한 원두에 여러 용량을 제공하는 단품이다.

## 3. Data Access

### 3.1. AI Data Feeder

인증 정보, 쿼리 파라미터, 요청 본문 없이 `GET`으로 카탈로그와 분류별 상세 JSON을 조회할 수 있다. 응답 JSON에는 다음 페이지 링크나 커서가 없고, 공식 안내에도 페이지 요청 방법이 없다.

| 경로 | 용도 | Content-Type | 본문 크기(bytes, 12-14 기준) |
| --- | --- | --- | ---: |
| [/ai](https://api.unspecialty.com/ai) | 열린 가격표와 판매 페이지 목록 | `text/html; charset=utf-8` | 4,546 |
| [/ai/llms.txt](https://api.unspecialty.com/ai/llms.txt) | 조회, 추천, 링크 사용 지침 | `text/plain; charset=utf-8` | 8,041 |
| [/ai/catalog.json](https://api.unspecialty.com/ai/catalog.json) | 현재 열린 가격표 전체의 상품 요약과 상세 파일 위치 | `application/json; charset=utf-8` | 51,844 |
| [/ai/products/blend.json](https://api.unspecialty.com/ai/products/blend.json) | 분류별 상세 JSON 예시(하우스 블렌드) | `application/json; charset=utf-8` | 14,567 |

[공식 안내](https://api.unspecialty.com/ai/llms.txt)에 따라 분류별 상세 경로는 `/ai/products/{slug}.json`이며 카탈로그의 `sources[].categories[].file`에서 확인할 수 있다. 2026-12-17 기준 커피 가격표의 상세 JSON 6개(`single-origin.json`, `special-single.json`, `blend.json`, `unspecialty-blend.json`, `easy.json`, `goods.json`)는 모두 `HTTP 200`을 반환했으며, 분류별 제공 건수는 `5.1절`에 정리했다.

**가격표 HTML 경로(`/ai/product/{id}`)는 상태 코드만으로 요청한 상품을 받았는지 판단하기 어렵다.** [AI 상세 1148](https://api.unspecialty.com/ai/product/1148)은 가격표 전체를 반환했지만, 단품 번호인 [AI 상세 776](https://api.unspecialty.com/ai/product/776)은 안내 홈으로 이동한 뒤에도 `HTTP 200`을 반환했다.

### 3.2. Website

12월 18일 비로그인 상태에서 [전체 원두 목록](https://unspecialty.com/product/all_beans.html?cate_no=85) 첫 페이지에 200개(품절 표시 45개), [두 번째 페이지](https://unspecialty.com/product/all_beans.html?cate_no=85&page=2)에 157개(전부 품절 표시)가 있었다. 세 번째 페이지에는 목록 구조만 남았다. 두 번째 페이지 상품도 쇼핑몰 통합 검색으로 찾을 수 있었다. 357개 번호에 당시 열린 월픽 가격표 번호는 없었다.

**상세 본문**은 자바스크립트 실행 후 달라진다. [1184의 원두 정보 응답](https://bean-metadata.dev-a86.workers.dev/v1/public/beans/1184)이 도착하면 화면에 맛 지표가 추가되고 요청이 실패하면 표시되지 않았다. 반면 [776](https://bean-metadata.dev-a86.workers.dev/v1/public/beans/776)은 필터 정보만 있고 [521](https://bean-metadata.dev-a86.workers.dev/v1/public/beans/521)은 `found=false`여도 상품 본문이 있었다.

**구매 조건**은 [1161](https://unspecialty.com/product/detail.html?product_no=1161)에서 WebMCP로 두 옵션 중 하나만 확인됐지만 화면에서 선택하면 두 옵션 모두 21,000원이었다. 776은 용량에 따라 9,000원과 20,000원이 표시됐다. 408은 상세에 ‘품절 (또는 판매 대기 상태)’로 표시됐다.

**본문 이미지**를 조사한 상세 표본 72건 중 10건은 이미지 중심이었고 5건은 본문에 추가 이미지가 있었다. [1203](https://unspecialty.com/product/detail.html?product_no=1203)은 레시피와 한글 표시사항이 이미지에 있었다. 직접 첨부된 이미지 16개의 전송량은 약 4.50MB였다.

### 3.3. WebMCP

쇼핑몰 상품 페이지(표본: [상품 776](https://unspecialty.com/product/detail.html?product_no=776))의 브라우저 컨텍스트에서 읽기 전용 도구 2개를 호출할 수 있다. **도구 등록이 세션 중 만료될 수 있으며, 등록 이름의 접미사가 다른 문서에서도 유지되는지는 미확인이다.** 도구 등록·호출 방식은 [Chrome의 WebMCP 설명](https://developer.chrome.com/docs/devtools/application/webmcp)과 [버전별 변경 기록](https://developer.chrome.com/docs/ai/webmcp/updates?hl=en)을 참고할 수 있다.

| 논리 도구명 | 입력 | 동작과 한계 |
| --- | --- | --- |
| `search-products` | 필수 `product_name`, 선택 `limit`, 가격·정렬·태그 조건 등 | 콜롬비아 엑셀소 마운틴 워터 디카페인으로 검색해 776 한 건을 반환했다. 전체 목록 열거를 보장하는 커서는 확인하지 못했다. |
| `search-products-detail` | 필수 정수 `product_no`, 선택 `shop_no`, `variants_verbose`, `navigate` | 같은 문서에서 다른 상품 번호를 연속 조회할 수 있다. 상세 옵션 확인에는 `variants_verbose=true`, `navigate=false`를 사용한다. |

## 4. Data Structure

### 4.1. Product Catalog

아래 `catalog.json` 구조와 `4.2절`의 `blend.json` 구조·산토네그로 예시는 **2026-12-14 표본(67개 상품 기준)**이다. 같은 상품 코드가 사흘 뒤 다른 원두에 쓰인 사례는 `4.4절`에 정리했다.

#### AI Data Feeder (`catalog.json`)

[catalog.json](https://api.unspecialty.com/ai/catalog.json)의 최상위 객체에는 생성 시각, 쇼핑몰 정보, 장바구니 링크 규칙, 가격표 목록이 있다. 아래 트리에서 `[]`는 배열을 나타낸다.

```text
catalog.json
├── generatedAt
├── store
│   ├── name, summary, en, origin, platform, currency
│   └── series[], brands[]
├── cartUrl
│   └── template, lines, help, note
└── sources[]
    ├── productNo, title, company, pageUrl, priceListJson, stockChecked
    ├── categories[]
    │   └── slug, count, file
    └── products[]
        ├── code, name, nameEnglish, category
        └── prices[], cupNotes, available, referenceImage, cartUrl
```

가격표의 `productNo`는 정수 `1148`, `company`는 문자열 `CLARIMENTO2`, `stockChecked`는 불리언 `true`였다. `pageUrl`은 [판매 페이지](https://unspecialty.com/product/detail.html?product_no=1148)를, `categories[].file`은 카테고리별 상세 JSON을 가리킨다. 별도 가격표를 가리키는 `priceListJson`은 조회하지 않았다.

| 상품 요약 필드 | 관찰한 타입 | 67개 상품에서 확인한 내용 |
| --- | --- | --- |
| `code`, `name`, `nameEnglish`, `category` | 문자열 | 가격표 내 코드, 한국어·영어 상품명, 카테고리 |
| `prices` | 배열 | 용량과 금액을 함께 표시한 가격 목록 |
| `cupNotes` | 문자열 또는 null | 문자열 62개, `null` 5개 |
| `available` | 불리언 | 상품 단위 판매 가능 여부 |
| `referenceImage`, `cartUrl` | 문자열 | 공식 이미지와 장바구니 추가 URL |

산토네그로 상품의 요약에서 URL 필드를 생략했다. 통화는 `store.currency`에 표시된 `KRW`다.

```json
{
  "code": "no12",
  "name": "산토네그로 (하우스 블렌드)",
  "nameEnglish": "Santo Negro Blend",
  "category": "blend",
  "prices": ["200g 10,000원", "500g 20,000원", "1kg 34,000원"],
  "cupNotes": "코코아, 마카다미아, 깊은 캐러멜, 깨끗한, 긴 여운",
  "available": true
}
```

#### 쇼핑몰 전체 원두 목록 HTML

2026-12-17 기준 쇼핑몰 목록 HTML에서는 `#product-data-source` 안의 `.hidden-product-item` 하나가 목록 항목 하나에 대응했다. `.pno`, `.pname`, `.pprice`, `.psummary`, `.psoldout`에서 각각 번호, 이름, 가격, 요약, 품절 표시를 확인했으며, 요약의 `U:{…}:U` 안에는 JSON이 들어 있다.

### 4.2. Product Details

[blend.json](https://api.unspecialty.com/ai/products/blend.json)의 최상위 `products` 배열에는 하우스 블렌드 4개가 있었으며, 네 상품 모두 `availability.listed`와 `availability.available`이 `true`였다. 아래 구조는 이 응답에서 관찰한 범위에 한정한다.

```text
blend.json
├── generatedAt, category, label, cartUrlHelp
└── products[]
    ├── productNo, code, no, name, nameEnglish, title
    ├── type, category, rendered, agtron, detailSource, sourceTitle, cartUrl
    ├── prices[]
    │   └── label, price, originalPrice
    ├── buttons[]
    │   └── btn, label, buy, soldout, price, cartCode
    ├── detail
    │   ├── headline[], description[], notices[], story[]
    │   ├── specs[]
    │   │   └── label, value
    │   └── gauges[]
    │       └── label, value, max
    ├── referenceImage
    │   └── url, alt, source
    └── availability
        ├── listed, available
        └── variants[]
            └── option, price, stock, selling, available
```

같은 산토네그로 상품의 상세 응답에서 식별 정보, 200g 옵션과 맛 지표를 발췌했다. 실제 상품에는 가격, 구매 버튼, 재고 옵션이 각각 3개 있었다.

```json
{
  "productNo": 1148,
  "code": "no12",
  "no": 12,
  "name": "산토네그로 (하우스 블렌드)",
  "prices": [
    {"label": "200g", "price": 10000, "originalPrice": 11000}
  ],
  "buttons": [
    {"btn": 1, "label": "200g", "soldout": false, "cartCode": "no12btn1"}
  ],
  "detail": {
    "specs": [{"label": "로스팅", "value": "Dark #75 / GIESEN W15"}],
    "gauges": [
      {"label": "산미", "value": 1, "max": 5},
      {"label": "바디감", "value": 2, "max": 5},
      {"label": "발효도", "value": 1, "max": 5}
    ],
    "notices": [],
    "story": []
  },
  "availability": {
    "listed": true,
    "available": true,
    "variants": [
      {"option": "200g", "price": 10000, "stock": 795, "selling": true, "available": true}
    ]
  }
}
```

| 항목 | 카탈로그 요약 | 하우스 블렌드 상세 |
| --- | --- | --- |
| 가격 | 용량과 금액을 합친 문자열 | 용량별 판매가와 정상가를 정수로 제공 |
| 맛과 구성 | `cupNotes` | `detail.specs[]`의 컵 노트, 로스팅, 블렌드 구성과 `detail.gauges[]`의 맛 지표 |
| 설명 | 요약 상품에 없음 | `detail.description[]`에 상품 설명, `detail.story[]`에 선정 이유나 생산자 이야기 |
| 판매 상태 | `available` | `availability` 객체에 등록 여부, 판매 가능 여부, 옵션별 재고 |
| 이미지 | URL 문자열 | `url`, `alt`, `source`가 있는 객체 |

산토네그로의 `detail.story`와 `detail.notices`는 빈 배열이었다. 카탈로그의 일부 `cupNotes`에서 관찰한 `null`과 구분된다. 사양과 맛 지표는 각 원소의 `label`이 항목의 의미를 나타내며, 맛 지표는 `value`와 `max`를 함께 제공한다.

### 4.3. Product Options

**월픽 상세**에서는 `prices[]`(용량별 금액), `buttons[]`(구매 버튼과 품절 표시), `availability.variants[]`(옵션별 가격과 재고)를 함께 확인해야 하며, 카탈로그의 `available`만으로 특정 용량의 재고를 알 수 없다.

**WebMCP(`search-products-detail`)**는 설명상 기본 모드 최대 5개, 상세 모드 최대 100개 옵션을 제공하지만, **옵션이 많은 상품에서는 `variants_truncated=false`여도 응답이 축약될 수 있다.** 응답은 JSON 문자열이며 바깥 객체의 `content[]`에 상품 JSON 텍스트와 별도 안내문이 섞일 수 있다.

| 상품 표본 | 상세 모드 수신 / 보고된 전체 | 관찰과 판단 |
| --- | --- | --- |
| 776 (단품) | 2 / 2 | 기본가 9,000원. 200g 추가금 0원과 500g 추가금 11,000원이 목록과 일치했다. |
| 1184 (단품) | 1 / 1 | 100g, 기본가 40,000원, 추가금 0원이었다. |
| 408 (단품·목록 품절) | 조회 오류 | 리소스를 찾지 못했다는 응답이었다. 원인을 품절로 확정할 수 없다. |
| 1148 (월픽 가격표) | **1 / 85** | `variants_truncated=false`였으나 별도 텍스트가 축약을 알렸다. 전달된 한 건도 분쇄도 안내지였다. 기본 모드에서는 2건만 전달됐다. |

### 4.4. Product Identification

**가격표 안의 상품 코드(`no`, `code`)는 고정 ID가 아니며, 가격표가 바뀌면 같은 코드가 다른 원두에 재사용된다.** `productNo`와 `code` 조합은 같은 시점의 요약과 상세 대조에만 유효하며, 시점을 넘거나 다른 가격표·쇼핑몰 단품과 연결하려면 추가 근거가 필요하다.

[공식 안내의 Cart links](https://api.unspecialty.com/ai/llms.txt)도 가격표 변경 시 순번이 재사용될 수 있다고 설명하며, 실제로 사흘 만에 같은 가격표 안에서 상품과 코드의 대응이 바뀌었다.

| 가격표 1148 | 2026-12-14 | 2026-12-17 |
| --- | --- | --- |
| `no12`가 가리킨 상품 | 산토네그로 | 과테말라 핀카 로즈마 시드라 워시드 |
| 산토네그로의 코드 | `no12` | `no8` |

같은 시점 안에서의 식별 범위는 다음과 같다(2026-12-14 산토네그로 기준).

| 식별 범위 | 필드와 관찰값 | 의미 |
| --- | --- | --- |
| 가격표 | `productNo = 1148` | 쇼핑몰의 가격표 번호 |
| 가격표 안의 상품 | `no = 12`, `code = "no12"` | 12번째 상품과 그 순번을 표현한 코드 |
| 상품 안의 구매 옵션 | `buttons[].btn = 1` | 첫 번째 구매 버튼인 200g 옵션 |
| 가격표 안의 구매 옵션 | `buttons[].cartCode = "no12btn1"` | 상품 순번과 구매 버튼 순번을 결합한 코드 |

12월 17일 가격표 1148 안에서 68개 코드는 모두 달랐지만 다른 가격표와는 코드가 겹쳤다. 또한 쇼핑몰 단품 1214와 월픽 1148의 `no13`은 이름이 유사하지만 로스터리가 각각 커피화 로스터스와 클라리멘토였다. 원산지·농장·품종·가공명이 같더라도 같은 판매 상품으로 단정하기 어렵다.

## 5. Data Quality

### 5.1. Completeness

**월픽의 `detail.description` 필드만 읽으면 싱글 계열 50개의 추천 근거를 모두 놓친다.** 2026-12-17 월픽 상세에서 싱글 계열 50개는 설명 배열이 비어 있고 `detail.story` 첫 항목(‘이 커피를 선택한 이유’)에 추천 근거가 있었으며, 블렌드 11개는 반대로 `detail.description`에만 내용이 있었다. 굿즈·기획상품 5개에는 커피 세트도 포함됐으나 모두 판매 불가였고 개별 맛 지표가 없었다.

아래 표에서 판매 가능은 `availability.available`이 참인 상품 수이며, 맛 지표·설명·이야기는 각각 `detail.gauges`, `detail.description`, `detail.story`에 내용이 있는 상품 수다.

| 상세 JSON | 상품 | 판매 가능 | 맛 지표 | 설명 | 이야기 |
| --- | ---: | ---: | ---: | ---: | ---: |
| [싱글 오리진](https://api.unspecialty.com/ai/products/single-origin.json) | 30 | 17 | 30 | 0 | 30 |
| [스페셜 싱글](https://api.unspecialty.com/ai/products/special-single.json) | 20 | 15 | 20 | 0 | 20 |
| [하우스 블렌드](https://api.unspecialty.com/ai/products/blend.json) | 4 | 4 | 4 | 4 | 0 |
| [언스페셜티 블렌드](https://api.unspecialty.com/ai/products/unspecialty-blend.json) | 7 | 5 | 7 | 7 | 0 |
| [이지 커피](https://api.unspecialty.com/ai/products/easy.json) | 2 | 2 | 2 | 1 | 1 |
| **커피 5개 분류 소계** | **63** | **43** | **63** | **12** | **51** |
| [굿즈·기획상품](https://api.unspecialty.com/ai/products/goods.json) | 5 | 0 | 0 | 5 | 0 |

**12월 17일 전체 원두 첫 페이지(200건)의 컵 노트 위치에는 비커피 구성품이 들어갈 수 있으며, 로스터리 값은 168개에만 있었다.** 구성은 `single` 129개, `blend` 47개, `unspecialty-blend` 23개, 기타 1개(튜브와 거치대)였고, 200개 모두 컵 노트와 옵션 문자열이 있었으며 서로 다른 로스터리명은 22개였다.

### 5.2. Consistency

12월 18일 카탈로그의 가격표 4개(1245, 1148, 1226, 1204)는 각각 상품 55개, 68개, 10개, 16개를 포함했다. 가격표 내부의 코드 중복은 없었다. 커피 가격표 1245와 1148은 코드 55개와 분류별 상세 파일 6개를 공유했다. 1245에서 `no3`은 굿즈, `no4`는 블렌드였다. 같은 가격표에서는 제외 상품도 같은 번호 체계를 사용하므로 커피 코드가 다른 상품과 겹치는지 전체 행에서 확인할 수 있다.

- **월픽**: 12월 17일 상세 파일 6개에서 분류별 상품 수와 가격표 번호·코드·상품명 조합이 카탈로그와 일치했다.
- **옵션 수**: 1148(월픽 가격표)의 WebMCP 응답은 `variants_truncated=false`였지만 별도 안내 블록과 실제 전달량이 축약을 보여 줬다. `variants_simple`의 고유 코드 수, `variants_total`, `variants_truncated`, 전체 `content[]`와 오류 여부를 함께 봐야 한다. 어느 단계에서 축약됐는지는 미확인이다.
- **판매 여부**: 408(단품)은 목록에 품절 표시가 있었고 상세 HTML은 열렸지만 WebMCP 조회는 실패했다. HTML의 공통 품절 문구나 WebMCP 오류만으로 판매 상태를 확정할 수 없다. WebMCP의 `selling`과 `display`도 수량 재고를 알려 주지 않는다.

### 5.3. Data Freshness

**열린 가격표 수와 상품 구성은 시점에 따라 변하며, 이름에 ‘블렌드’가 들어간 비커피 상품도 가격표에 포함될 수 있다.** 2026-12-17에 추가 관찰한 [귤메달 1226](https://unspecialty.com/product/detail.html?product_no=1226) 10개와 [오페퍼 1204](https://unspecialty.com/product/detail.html?product_no=1204) 16개는 비커피 상품이었고, 오페퍼에도 이름에 ‘블렌드’가 들어간 상품이 있어 이름만으로 커피 여부를 구분하기 어렵다.

| 항목 | 2026-12-14 | 2026-12-17 |
| --- | ---: | ---: |
| 열린 가격표 | 1개 | 3개 |
| 전체 상품 | 67개 | 94개 |
| 클라리멘토 가격표 1148 | 67개 | 68개 |
| 1148의 언스페셜티 블렌드 | 6개 | 7개 |
| 1148에서 컵 노트가 있는 상품 | 62개 | 63개 |

**카탈로그와 상세 JSON의 생성 시각(`generatedAt`)은 서로 다르며, 결제 기준은 쇼핑몰의 현재 값이다.** 두 날짜 모두 파일별 생성 시각이 달랐고(12월 14일에는 상세가 카탈로그보다 약 3분 8초 먼저 생성), 관찰된 타임스탬프 차이는 다음과 같다.

| 조사일(KST) | 응답 | `generatedAt` (UTC) |
| --- | --- | --- |
| 2026-12-14 | 카탈로그 | `2026-12-13T21:24:29.980Z` |
| 2026-12-14 | 하우스 블렌드 | `2026-12-13T21:21:21.543Z` |
| 2026-12-17 | 카탈로그, 10시 11분경 조회 | `2026-12-17T01:08:36.156Z` |
| 2026-12-17 | 상세 6개 파일 | `2026-12-17T01:08:36.156Z`~`01:11:09.150Z` |

- **판매 기간 표기**: `openDate`에 월·일만 있는 사례가 있어 판매 연도와 기간은 별도 확인이 필요하다.
- **가격·재고 기준**: 공식 안내에 따르면 가격과 재고는 생성 시점의 값이며 결제 시 쇼핑몰의 값이 기준이다.
- **캐시와 조건부 요청**: 카탈로그와 상세 JSON에 `Cache-Control: public, max-age=300`과 약한 `ETag`(12월 14일 기준)가 있었고 `Last-Modified`나 요청 한도 관련 헤더는 없었다. 12월 17일 카탈로그의 ETag로 조건부 요청을 한 차례 보낸 결과는 `HTTP 200`이었다. 캐시 유효 기간 300초로 갱신 주기나 요청 한도를 추정할 수 없다.

## 6. Data Usage and Restrictions

### 6.1. Collection and Access

- **API 호스트**: [api.unspecialty.com/robots.txt](https://api.unspecialty.com/robots.txt)는 일반 에이전트에 전체 경로를 열어 뒀다.
- **쇼핑몰**: [unspecialty.com/robots.txt](https://unspecialty.com/robots.txt)는 `/api`, `/exec/front/`, `/member/` 등을 제한한다. 조사한 상품 목록·상세 경로는 해당 제한 밖이다.
- **WebMCP**: WebMCP의 내부 요청 경로가 공개 API로 제공되는지는 확인되지 않았다.

[공식 AI 이용 안내](https://api.unspecialty.com/ai/llms.txt)는 카탈로그에서 취향과 예산에 맞는 상품을 고르고 상세 데이터에서 추천 근거를 확인하는 절차를 설명하며, 판매할 수 없거나 판매 시작일이 아직 오지 않은 상품은 추천에서 제외하거나 해당 상태를 명확히 알리도록 안내한다.

### 6.2. Retention and Redistribution

[언스페셜티 몰 이용약관 제22조](https://unspecialty.com/member/agreement.html)는 몰에 지식재산권이 귀속되는 정보를 사전 승낙 없이 영리 목적으로 복제·배포 등으로 이용하거나 제3자에게 이용하게 하는 행위를 제한한다. 이 조항이 AI Data Feeder의 개별 데이터에 적용되는 범위와 별도 라이선스의 존재는 확인하지 못했다.

| 활용 방식 | 조사 결과 |
| --- | --- |
| 정기 자동 수집 | 허용 여부와 요청 빈도 미확인 |
| 원본 JSON의 로컬 보존 | 시점별 보존 허용 여부와 보존 기간 미확인 |
| 가공 데이터와 임베딩의 저장 | 파생 데이터의 영속적 저장 허용 범위 미확인 |
| 공개 저장소 업로드와 재배포 | 원본 및 파생 데이터의 공개 허용 범위 미확인 |

쇼핑몰 표본에는 `Cache-Control: no-store`도 있었다. [몰 약관](https://unspecialty.com/member/agreement.html)과 공식 안내에서 전체 HTML의 보존과 WebMCP 반복 조회·결과 저장에 관한 명시적 허용 범위는 확인하지 못했다. 전체 페이지를 보존할 때는 상품 외에 후기나 식별 정보가 포함되는지도 확인할 필요가 있다.

### 6.3. Attribution and Presentation

- **상품명과 탐색 링크**: [공식 표시 및 링크 지침](https://api.unspecialty.com/ai/llms.txt)에 따라 번역한 상품명에 한국어 원명을 병기하고, 단순 탐색에는 `sources[].pageUrl`을 사용한다.
- **장바구니 링크 주의**: `cartUrl`을 열면 장바구니가 변경된다. 상품을 소개할 때는 판매 페이지 링크와 구분해야 한다.
- **이미지 표시**: 해당 상품의 `referenceImage`만 사용하며, 값이 `null`이면 이미지를 표시하지 않는다. 대체 텍스트는 상세 응답의 `referenceImage.alt`를 사용한다.
- **출처·라이선스 고지**: 별도의 필수 출처 표기 문구나 라이선스 고지 형식은 확인하지 못했다.

## 7. Open Questions

| 확인할 질문 | 판단에 미치는 영향 |
| --- | --- |
| 재판매나 가격표 수정 뒤에도 유지되는 원두 ID가 있는가? | 월픽과 일반 상품, 서로 다른 시점의 원두 연결 |
| 과거 가격표 조회, 고정 갱신 주기, 요청 한도와 조건부 요청의 `304 Not Modified` 지원 범위는 무엇인가? | 과거 상품과 판매 상태의 재확인 가능성 |
| WebMCP의 옵션 축약 조건과 전체 옵션 조회 방법은 무엇인가? | 용량별 가격과 구매 가능성 비교 |
| 정기 조회, 원본·가공 데이터 보존 및 외부 제공은 어느 범위까지 허용되는가? | 원본 재사용과 추천 결과의 표시 범위 |
