# Unspecialty 상품 데이터

[Unspecialty AI Data API](https://api.unspecialty.com/ai)에서 수집한 상품 정보를 시점별로 보관합니다.
Unspecialty에서 **가격표(price list)**는 하나의 판매 페이지에 등록된 상품과 가격을 정리한 목록입니다.

**예시**
```text
카탈로그
└── 가격표 (1148): 클라리멘토
    ├── 상품 (no1): 오렌지 코지 (언스페셜티 블렌드)
    ├── …
    ├── 상품 (no16): #267 과테말라 핀카 로즈마 시드라 워시드
    └── …
```

## 수집 범위

[공식 카탈로그](https://api.unspecialty.com/ai/catalog.json)에 등록된 모든 가격표를 수집합니다.

향미와 상품 정보를 바탕으로 커피를 추천하는 것이 목적이므로 굿즈 및 선물 세트(`goods`)는 제외합니다.

## 스냅샷 구성

스냅샷 폴더 이름은 수집 시작 시각을 UTC 기준 `YYYY-MM-DDTHHmmssZ` 형식으로 나타냅니다.

```text
snapshots/
└── 2026-12-10T141804Z/
    ├── catalog.json           # 가격표와 상품 요약
    ├── manifest.json          # 수집 기록과 검증 결과
    └── products/              # 카테고리별 상품 상세 정보
        ├── blend.json
        ├── easy.json
        ├── single-origin.json
        ├── special-single.json
        └── unspecialty-blend.json
```

## 상품 조회

### 카탈로그에서 상세 정보 찾기

1. 예시 스냅샷의 `catalog.json`에서 가격표 `1148`의 상품 `no16`을 찾습니다.
2. 상품의 `category` 값이 `single-origin`이므로 `products/single-origin.json`을 엽니다.
3. 상세 파일의 `products[]`에서 아래 두 값을 대조합니다.

| 식별자 | 카탈로그 | 상품 상세 | 예시 |
| --- | --- | --- | --- |
| 가격표 번호 | `sources[].productNo` | `products[].productNo` | `1148` |
| 상품 코드 | `sources[].products[].code` | `products[].code` | `no16` |

### 주요 필드

#### Catalog

| 필드 | 내용 |
| --- | ---|
| `sources[].pageUrl` | 가격표의 판매 페이지 |
| `sources[].products[].referenceImage` | 상품 이미지 URL |

#### Detail

| 필드 | 내용 |
| --- | ---|
| `products[].detail.specs` | 생산 정보 |
| `products[].detail.gauges`| 향미 수치 |
| `products[].detail.story`| 상품 소개 원문 |
| `products[].prices` | 중량별 상품 가격 |
| `products[].availability` | 판매 상태와 옵션별 재고 |
| `products[].referenceImage.url` | 상품 이미지 URL |
| `products[].referenceImage.alt` | 이미지 대체 텍스트 |
| `products[].referenceImage.source` | 이미지 출처 |
| `products[].cartUrl` | 장바구니에 상품을 추가하는 링크 |

가격과 재고는 각 파일의 응답 생성 시각(`generatedAt`)을 기준으로 합니다. 파일마다 생성 시각이 다를 수 있습니다.

## 데이터 특성과 유의사항

- [수집 범위](#수집-범위)에 포함된 항목은 원본 API 응답의 필드, 값, 배열 순서를 유지합니다.
- 카탈로그와 상세 파일을 대조해 상품 누락·중복 여부와 가격표 번호, 상품 코드, 카테고리, 상품명의 일치 여부를 확인합니다.
- 빈 배열, `null`, 필드 누락을 구분해 원본 그대로 보존합니다.
- `manifest.json`의 `validation.status`에서 검증 결과를, `validation.warnings`에서 경고를 확인할 수 있습니다.
