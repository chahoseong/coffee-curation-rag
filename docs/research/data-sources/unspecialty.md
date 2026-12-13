# Unspecialty Data Source Analysis

## 1. Overview

2026-12-14(KST)에 [Unspecialty AI Data Feeder](https://api.unspecialty.com/ai)를 조사했다. 이 문서는 Data Collection과 Raw Data Store를 설계할 때 참조할 데이터 제공 범위, 응답 구조 및 이용 조건을 기록한다.

조사 당시 열린 가격표는 클라리멘토 12월 커피 월픽 1개였다. 카탈로그에는 6개 카테고리의 상품 67개가 있었고, 하우스 블렌드 상세 응답에는 해당 카테고리의 상품 4개가 있었다. 카탈로그에서 수집 대상을 파악하고 상세 응답에서 맛 특성과 용량별 가격을 확인할 수 있다.

**원본의 장기 보존과 재배포에 대한 허용 범위는 확인되지 않았다.** [공식 AI 이용 안내](https://api.unspecialty.com/ai/llms.txt)는 상품 조회와 추천 방법을 설명한다. 정기 수집과 로컬 보존을 계획할 때는 4절의 이용 조건을 별도로 검토해야 한다.

## 2. Data Access

### 2.1. Endpoints

기준 URL은 `https://api.unspecialty.com/ai`이다. 아래 표에서 ‘직접 조회’는 HTTP 응답을 확인한 경로를, ‘안내 확인’은 공식 페이지나 카탈로그에서 링크만 확인한 경로를 뜻한다.

| 경로 | 용도 | 조사 범위 |
| --- | --- | --- |
| [/ai](https://api.unspecialty.com/ai) | 열린 가격표와 판매 페이지 목록 | 직접 조회 |
| [/ai/llms.txt](https://api.unspecialty.com/ai/llms.txt) | 데이터 조회, 추천 및 링크 사용 지침 | 직접 조회 |
| [/ai/catalog.json](https://api.unspecialty.com/ai/catalog.json) | 열린 가격표 전체의 상품 요약과 상세 파일 위치 | 직접 조회 |
| [/ai/product/1148](https://api.unspecialty.com/ai/product/1148) | 가격표 번호 1148의 상품 상세 HTML | 안내 확인 |

카테고리별 상세 JSON의 경로는 `/ai/products/{slug}.json`이다. 상품 수는 카탈로그의 `sources[].products[]`를 `category`별로 집계한 값이며 [공식 안내](https://api.unspecialty.com/ai/llms.txt)의 수치와 일치했다.

| 상세 파일 | 카테고리 | 상품 수 | 조사 범위 |
| --- | --- | ---: | --- |
| [blend.json](https://api.unspecialty.com/ai/products/blend.json) | 하우스 블렌드 | 4 | 직접 조회 |
| [easy.json](https://api.unspecialty.com/ai/products/easy.json) | 이지 커피 | 2 | 안내 확인 |
| [goods.json](https://api.unspecialty.com/ai/products/goods.json) | 굿즈·기획상품 | 5 | 안내 확인 |
| [single-origin.json](https://api.unspecialty.com/ai/products/single-origin.json) | 싱글 오리진 | 30 | 안내 확인 |
| [special-single.json](https://api.unspecialty.com/ai/products/special-single.json) | 스페셜 싱글 | 20 | 안내 확인 |
| [unspecialty-blend.json](https://api.unspecialty.com/ai/products/unspecialty-blend.json) | 언스페셜티 블렌드 | 6 | 안내 확인 |
| **합계** | | **67** | |

### 2.2. Request and Response

직접 조회한 네 경로 모두 인증 정보, 쿼리 파라미터, 요청 본문 없이 `GET` 요청을 보내 `200 OK`를 받았다. 아래 크기는 HTTP 헤더를 제외한 응답 본문의 바이트 수다. 두 JSON 응답은 실측 크기와 `Content-Length`가 일치했다.

| 요청 경로 | Content-Type | 본문 크기(bytes) |
| --- | --- | ---: |
| `/ai` | `text/html; charset=utf-8` | 4,546 |
| `/ai/llms.txt` | `text/plain; charset=utf-8` | 8,041 |
| `/ai/catalog.json` | `application/json; charset=utf-8` | 51,844 |
| `/ai/products/blend.json` | `application/json; charset=utf-8` | 14,567 |

### 2.3. Data Coverage and Pagination

[공식 안내](https://api.unspecialty.com/ai/llms.txt)에 따르면 카탈로그의 범위는 **현재 열린 모든 가격표**다. 조사 당시 카탈로그 한 응답에 상품 67개가 모두 들어 있었다. 두 JSON 응답에서 다음 페이지 링크나 커서가 관찰되지 않았고, 안내에도 페이지 요청 방법은 없었다. 과거 가격표의 조회 가능 여부는 확인하지 못했다.

### 2.4. Rate Limits and Data Freshness

공식 안내에서 요청 횟수 제한이나 고정 갱신 주기를 찾지 못했다. 두 JSON 응답에는 `Cache-Control: public, max-age=300`과 약한 `ETag`가 있었고, 요청 한도 관련 헤더와 `Last-Modified`는 관찰되지 않았다. 300초는 캐시 유효 기간이다. 이 값으로 데이터 갱신 주기나 허용 요청 빈도를 판단할 수 없다.

| 응답 | 본문의 `generatedAt` (UTC) |
| --- | --- |
| [catalog.json](https://api.unspecialty.com/ai/catalog.json) | `2026-12-13T21:24:29.980Z` |
| [blend.json](https://api.unspecialty.com/ai/products/blend.json) | `2026-12-13T21:21:21.543Z` |

상세 데이터는 카탈로그보다 약 3분 8초 먼저 생성됐다. 공식 안내는 가격과 재고가 생성 시점의 값이며 결제 시에는 쇼핑몰의 값이 기준이라고 설명한다.

## 3. Data Structure

### 3.1. Product Catalog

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

### 3.2. Product Details

[blend.json](https://api.unspecialty.com/ai/products/blend.json)의 최상위 `products` 배열에는 하우스 블렌드 4개가 있었다. 네 상품 모두 `availability.listed`와 `availability.available`이 `true`였다. 아래 구조는 이 응답에서 관찰한 범위에 한정한다.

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
| 설명 | 요약 상품에 없음 | `detail.description[]`에 상품 설명, `detail.story[]`에 생산자 이야기 |
| 판매 상태 | `available` | `availability` 객체에 등록 여부, 판매 가능 여부, 옵션별 재고 |
| 이미지 | URL 문자열 | `url`, `alt`, `source`가 있는 객체 |

산토네그로의 `detail.story`와 `detail.notices`는 빈 배열이었다. 카탈로그의 일부 `cupNotes`에서 관찰한 `null`과 구분된다. 사양과 맛 지표는 각 원소의 `label`이 항목의 의미를 나타내며, 맛 지표는 `value`와 `max`를 함께 제공한다.

### 3.3. Product Identification

산토네그로는 카탈로그에서 `productNo`가 `1148`인 가격표의 `code`가 `no12`인 상품이다. 상세 응답에서는 두 값이 상품 객체에 함께 들어 있다.

| 식별 범위 | 필드와 관찰값 | 의미 |
| --- | --- | --- |
| 가격표 | `productNo = 1148` | 쇼핑몰의 가격표 번호 |
| 가격표 안의 상품 | `no = 12`, `code = "no12"` | 12번째 상품과 그 순번을 표현한 코드 |
| 상품 안의 구매 옵션 | `buttons[].btn = 1` | 첫 번째 구매 버튼인 200g 옵션 |
| 가격표 안의 구매 옵션 | `buttons[].cartCode = "no12btn1"` | 상품 순번과 구매 버튼 순번을 결합한 코드 |

[공식 안내의 Cart links](https://api.unspecialty.com/ai/llms.txt)에 따르면 가격표가 바뀌면 같은 순번이 다른 상품을 가리킬 수 있다. 이번 조사에서는 `productNo`와 `code`로 두 응답의 상품을 대조할 수 있었지만, 이 조합이 여러 시점에 걸쳐 같은 상품을 식별한다는 보장은 확인되지 않았다.

## 4. Data Usage and Restrictions

### 4.1. Data Collection and Usage

[공식 AI 이용 안내](https://api.unspecialty.com/ai/llms.txt)는 카탈로그에서 취향과 예산에 맞는 상품을 고르고 상세 데이터에서 추천 근거를 확인하는 절차를 설명한다. 판매할 수 없거나 판매 시작일이 아직 오지 않은 상품은 추천에서 제외하거나 해당 상태를 명확히 알리도록 안내한다.

인증 없이 조회에 성공한 사실만으로 자동 수집이나 영속적 저장 권한까지 판단할 수 없다. 아래에서 ‘미확인’은 허용 근거를 찾지 못했다는 뜻이며, 프로젝트에서는 이를 허용으로 간주하지 않는다.

### 4.2. Data Retention and Redistribution

[언스페셜티 몰 이용약관 제22조](https://www.unspecialty.com/member/agreement.html)는 몰에 지식재산권이 귀속되는 정보를 사전 승낙 없이 영리 목적으로 복제·배포 등으로 이용하거나 제3자에게 이용하게 하는 행위를 제한한다. 이 조항이 AI Data Feeder의 개별 데이터에 적용되는 범위와 별도 라이선스의 존재는 확인하지 못했다.

| 활용 방식 | 조사 결과 |
| --- | --- |
| 정기 자동 수집 | 허용 여부와 요청 빈도 미확인 |
| 원본 JSON의 로컬 보존 | 시점별 보존 허용 여부와 보존 기간 미확인 |
| 가공 데이터와 임베딩의 저장 | 파생 데이터의 영속적 저장 허용 범위 미확인 |
| 공개 저장소 업로드와 재배포 | 원본 및 파생 데이터의 공개 허용 범위 미확인 |

### 4.3. Attribution and Presentation

[공식 표시 및 링크 지침](https://api.unspecialty.com/ai/llms.txt)은 번역한 상품명에 한국어 원명을 병기하고, 단순 탐색에는 `sources[].pageUrl`을 사용하도록 안내한다. 이미지에는 해당 상품의 `referenceImage`만 사용하며, 값이 `null`이면 이미지를 표시하지 않는다. 대체 텍스트는 상세 응답의 `referenceImage.alt`를 사용한다.

별도의 필수 출처 표기 문구나 라이선스 고지 형식은 확인하지 못했다.

## 5. Design Considerations

다음은 조사 결과를 [Ingestion Application의 책임 분리](../../architecture/ingestion-application.md)와 [Raw Data Store의 재처리 목적](../../architecture/overview.md)에 비추어 검토할 사항이다. 저장 구조와 내부 상품 모델은 후속 설계에서 결정한다.

### 5.1. Data Collection

- **수집 대상 선택.** `categories[].file`에서 상세 파일을 찾을 수 있다. 굿즈·기획상품도 포함되므로 커피 추천에 필요한 범위를 먼저 정하고, 상세 조회 대상은 선택한 카테고리로 한정할 수 있다. `cartUrl`은 열면 장바구니가 변경되므로 수집 과정에서 따라가지 않는다.
- **응답 간 대조.** 카탈로그와 상세 데이터의 생성 시각이 다르다. 상품 수나 이름이 일치하지 않을 때는 요청 실패와 가격표 변경 가능성을 구분할 수 있도록 응답별 생성 시각과 수신 결과를 함께 검토한다.
- **상품과 옵션 구분.** 같은 가격표 안에서는 상품 코드로 요약과 상세를 대조하고, 용량별 판매 상태는 해당 옵션에서 확인할 수 있다. 여러 시점의 상품을 연결할 때는 순번 재사용 여부를 검토해야 한다.

### 5.2. Raw Data Store

- **보존 범위.** 카탈로그만 보존하면 상세 응답의 맛 지표와 옵션별 재고를 다시 추출할 수 없다. 원본 보존 권한과 기간을 확인한 뒤 재처리에 필요한 응답의 범위를 정해야 한다.
- **시점과 완전성.** 제공자의 `generatedAt`과 실제 수집 시각을 구분하면 각 응답이 어느 시점의 상품을 담았는지 추적할 수 있다. 요청 URL, 응답 상태, 예상 상품 수와 실제 건수는 일부 상세 파일이 빠졌는지 판단하는 근거가 된다.
- **재현 가능성.** 같은 URL이 이후 다른 내용을 반환할 수 있다. 본문 해시는 동일한 원본인지 비교하는 데 쓸 수 있지만, 당시 응답을 다시 처리하려면 그 원본에 접근할 수 있어야 한다.

## 6. Open Questions

| 추가로 확인할 질문 | 영향을 받는 설계 판단 |
| --- | --- |
| 정기 수집, 로컬 원본 보존, 파생 데이터 저장과 공개를 각각 어디까지 허용하는가? | 수집 운영 여부, 보존 기간, 외부 공유 범위 |
| 가격표 수정이나 재판매 이후에도 유지되는 상품 ID가 있는가? | 시점 간 상품 연결 및 중복 판정 |
| 요청 한도와 갱신 주기는 무엇이며 조건부 요청에 `304 Not Modified`를 지원하는가? | 수집 주기와 재조회 방식 |
| 과거 가격표와 특정 시점의 원본을 다시 조회할 수 있는가? | 재수집과 재처리 가능 범위 |
| 나머지 5개 카테고리에서 필드와 타입이 어떻게 달라지는가? | 출처별 추출 및 누락값 처리 |
| 여러 가격표가 열릴 때 상세 파일은 어떻게 구성되며 응답 간 일관성을 보장하는가? | 가격표별 건수 검증과 불일치 처리 |
