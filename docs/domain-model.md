# Coffee Curation System — Domain Model

## Contents

1. [Introduction](#1-introduction)
2. [Domain Overview](#2-domain-overview)
3. [Coffee and Roastery](#3-coffee-and-roastery)
4. [Origin and Composition](#4-origin-and-composition)
5. [Curation](#5-curation)
6. [Purchase Information](#6-purchase-information)
7. [Identity and Provenance](#7-identity-and-provenance)
8. [Domain Rules in Practice](#8-domain-rules-in-practice)

## 1. Introduction

Coffee Curation System은 외부 전문가의 큐레이션을 바탕으로 사용자의 취향과 구매 조건에 맞는 커피를 추천한다.

이 문서는 다양한 출처에서 수집한 커피 정보를 일관되게 표현하고 관리하기 위한 도메인 모델을 정의한다.

## 2. Domain Overview

### 2.1. Core Concepts

| 질문 | 확인할 정보 |
| --- | --- |
| 어떤 커피인가? | `Coffee`의 이름, 구성 유형, 배전도, 디카페인 여부 |
| 누가 로스팅했는가? | `Roastery`의 이름 |
| 어떤 원두를 사용했는가? | `BeanComponent`별 생산지, 품종, 가공 방식, 배합 비율과 `AltitudeRange`의 재배 고도 |
| 어떤 맛과 향이 나는가? | `Curation`의 컵 노트와 설명, `CurationRating`의 항목별 평가 |
| 어디에서 얼마에 살 수 있는가? | `PurchaseInfo`의 판매처와 페이지, `PurchaseOption`별 중량과 가격 |

### 2.2. Domain Relationships

`Coffee`와 `Roastery`는 식별자로 구분하는 **엔티티(Entity)**다. 나머지 여섯 클래스는 **값 객체(Value Object)**다. 예를 들어 재배 고도는 범위만으로 의미가 결정되므로 별도 식별자가 필요 없다.

```mermaid
classDiagram
    direction TB
    class Roastery {
        <<Entity>>
    }
    class Coffee {
        <<Entity>>
    }
    class BeanComponent {
        <<ValueObject>>
    }
    class AltitudeRange {
        <<ValueObject>>
    }
    class Curation {
        <<ValueObject>>
    }
    class CurationRating {
        <<ValueObject>>
    }
    class PurchaseInfo {
        <<ValueObject>>
    }
    class PurchaseOption {
        <<ValueObject>>
    }
    Roastery "0..1" -- "0..*" Coffee : roasts
    Coffee "1" *-- "0..*" BeanComponent : bean_components
    Coffee "1" *-- "1" Curation : curation
    Coffee "1" *-- "0..1" PurchaseInfo : purchase_info
    BeanComponent "1" *-- "0..1" AltitudeRange : altitude
    Curation "1" *-- "0..*" CurationRating : ratings
    PurchaseInfo "1" *-- "0..*" PurchaseOption : options
```

마름모는 포함 관계를, 양 끝의 숫자는 연결할 수 있는 객체 수를 나타낸다.

### 2.3. Coffee Model Example — Santo Negro

**산토네그로**는 원두 세 가지를 섞은 블렌드로, 세 가지 용량으로 판매됐다. 아래 정보는 2026년 12월 14일 수집한 Unspecialty 월픽 자료를 기준으로 한다.

| 개념 | 산토네그로에 해당하는 값 |
| --- | --- |
| 로스터리 `Roastery` | 클라리멘토 |
| 커피 `Coffee` | 산토네그로 (하우스 블렌드), `BLEND`, `DARK` |
| 구성 원두 `BeanComponent` 3개 | 브라질 35%, 우간다 35%, 인도 30% |
| 큐레이션 `Curation`의 컵 노트 | 코코아, 마카다미아, 깊은 캐러멜, 깨끗한, 긴 여운 |
| 항목별 평가 `CurationRating` 3개 | 산미 1/5, 바디감 2/5, 발효도 1/5 |
| 구매 정보 `PurchaseInfo` 1개 | Unspecialty의 [12월 월픽 판매 페이지](https://unspecialty.com/product/detail.html?product_no=1148) |
| 구매 옵션 `PurchaseOption` 3개 | 200g 10,000원 · 500g 20,000원 · 1kg 34,000원 |

“코코아 향이 나고 500g에 2만 원 이하인 원두”를 찾는다면 컵 노트에서 ‘코코아’를, 500g 옵션에서 판매가 20,000원을 확인한다.

## 3. Coffee and Roastery

### 3.1. Coffee

`Coffee`는 [한 스냅샷에서 식별한](#72-coffee-identity) 로스팅된 커피 원두 한 종류를 나타낸다.

- **포함** — 싱글 오리진과 블렌드 모두 디카페인 여부와 관계없이 포함한다. 같은 커피의 홀빈과 분쇄 원두는 하나의 `Coffee`로 표현한다.
- **제외** — 드립백, 캡슐, 인스턴트커피, 여러 커피를 묶은 기획 세트 자체는 제외한다.

| 속성 | 타입 | 필수 여부 | 의미 |
| --- | --- | --- | --- |
| `coffee_id` | `UUID` | 필수 | 커피의 내부 식별자 |
| `name` | `str` | 필수 | 원본 커피명 |
| `english_name` | `str` | 선택 | 영문명 |
| `roastery` | `Roastery` | 선택 | 매핑으로 식별한 로스터리 |
| `composition_type` | `CompositionType` | 선택 | 싱글 오리진 또는 블렌드 |
| `is_decaf` | `bool` | 선택 | 카페인 제거 여부 |
| `roast_level` | `RoastLevel` | 선택 | 5단계로 표준화한 배전도 |
| `original_roast_level` | `str` | 선택 | 출처에서 제공한 배전도 명칭 |
| `bean_components` | `list[BeanComponent]` | 0개 이상 | 각 원두의 생산 정보와 배합 비율 |
| `curation` | `Curation` | 필수 1개 | 외부의 평가와 설명 |
| `purchase_info` | `PurchaseInfo` | 0~1개 | 구매 경로와 판매 조건 |

### 3.2. Roastery

`Roastery`는 커피를 로스팅하는 주체다. 출처별 명칭을 연결하는 기준은 [로스터리 식별 규칙](#73-roastery-identity)을 따른다.

| 속성 | 타입 | 필수 여부 | 의미 |
| --- | --- | --- | --- |
| `roastery_id` | `UUID` | 필수 | 로스터리의 내부 식별자 |
| `name` | `str` | 필수 | 대표 명칭 |
| `english_name` | `str` | 선택 | 영문명 |

### 3.3. Composition and Decaffeination

- **구성 유형**은 `SINGLE_ORIGIN` 또는 `BLEND`다. 원두 구성이 일부만 공개될 수 있으므로 원두 개수로 추론하지 않는다. 유형을 확인할 수 없으면 `None`으로 둔다.
- **디카페인 여부**는 구성 유형과 독립적이다. 디카페인 블렌드는 `BLEND`와 `True`로, 디카페인 여부가 불분명한 블렌드는 `BLEND`와 `None`으로 표현한다.

### 3.4. Roast Level

출처마다 배전도 분류 기준이 다를 수 있어 데이터셋별로 원본 명칭을 5단계 배전도에 매핑한다.

**배전도 분류**

| 열거형 값 | 표시명 | 한글 표현 |
| --- | --- | --- |
| `LIGHT` | Light | 약배전 |
| `MEDIUM_LIGHT` | Medium Light | 중약배전 |
| `MEDIUM` | Medium | 중배전 |
| `MEDIUM_DARK` | Medium Dark | 중강배전 |
| `DARK` | Dark | 강배전 |

**원본 명칭의 변환**

| 원본 배전도 정보 | `original_roast_level` | `roast_level` |
| --- | --- | --- |
| `Dark #75 / GIESEN W15` | `Dark` | `DARK` |
| 명칭은 있으나 매핑 불가 | 원본 명칭 | `None` |
| 정보 없음 | `None` | `None` |

로스팅 번호와 장비명은 원본 파일에 보존한다.

## 4. Origin and Composition

### 4.1. BeanComponent

`BeanComponent`는 원두 한 종류의 생산 정보와 배합 비율을 담는다. 카라멜로에 들어간 에티오피아 원두 세 가지처럼 생산국이 같아도 각각 구분한다.

모든 속성은 선택 사항이지만 **유효한 값이 하나 이상** 있어야 한다.

| 속성 | 타입 | 의미와 표준화 규칙 |
| --- | --- | --- |
| `country_code` | `str` | 생산국의 ISO 3166-1 alpha-2 코드. 에티오피아는 `ET` |
| `region` | `str` | 생산 지역의 원본 명칭 |
| `farm` | `str` | 농장의 원본 명칭 |
| `processing_facility` | `str` | 가공 시설의 원본 명칭 |
| `producer` | `str` | 생산자 또는 생산자 단체의 원본 명칭 |
| `varieties` | `list[str]` | 품종별로 한 항목씩 기록 |
| `process` | `str` | 가공 방식의 복합 표현과 세부 조건 보존 |
| `altitude` | `AltitudeRange` | 미터 단위 재배 고도 |
| `lot` | `str` | 출처의 생산 로트 표기 |
| `ratio_percent` | `Decimal` | 출처가 명시한 배합 비율(%) |

**품종과 가공 방식**은 의미가 같다고 확인한 표기만 대표 영문 명칭으로 통일한다. 미등록 표현은 원문을 유지한다. `Anaerobic Natural`을 `Natural`로 줄이면 발효 조건이 사라진다.

**배합 비율**

- 개별 비율은 0% 초과 100% 이하다.
- 일부 비율만 공개하거나 반올림할 수 있으므로 합계가 정확히 100%일 필요는 없다.
- 합계가 100%를 초과하면 경고를 기록한다.
- 누락된 값을 역산하거나 합계를 보정하지 않는다.

### 4.2. AltitudeRange

`min_meters`와 `max_meters`는 `Decimal`이며 하나 이상이 필요하다. 두 값이 있으면 최솟값은 최댓값 이하여야 한다.

| 원본 표현 | `min_meters` | `max_meters` |
| --- | --- | --- |
| 1,800m | 1800 | 1800 |
| 1.8~2.0km | 1800 | 2000 |
| 1,800m 이상 | 1800 | `None` |
| 2,000m 이하 | `None` | 2000 |

고도가 없으면 `altitude`는 `None`이다. 단위나 범위가 불분명하면 수치를 추정하지 않는다.

## 5. Curation

### 5.1. Curation Requirements

`Curation`은 외부 전문가가 커피를 평가하고 소개한 내용이다.

**`cup_notes` 또는 `description`에 유효한 항목이 하나 이상 있어야 한다.** 빈 항목과 공백뿐인 항목은 제외한다.

| 속성 | 타입 | 의미 |
| --- | --- | --- |
| `headline` | `list[str]` | 커피의 특징을 압축해 표현한 원본 문구 |
| `cup_notes` | `list[str]` | 맛, 향, 질감, 여운 등을 표현한 컵 노트 |
| `ratings` | `list[CurationRating]` | 제공자가 명시한 항목별 수치 평가 |
| `description` | `list[str]` | 커피의 특징, 평가, 선정 이유와 추천 의견 |
| `story` | `list[str]` | 생산자, 농장과 커피의 배경 이야기 |

설명과 이야기는 원본 문단 순서를 유지한다. `description`에는 외부 큐레이터가 밝힌 선정 이유를 기록하며, 시스템이 사용자별로 생성한 추천 이유는 포함하지 않는다.

### 5.2. Cup Notes

- 데이터셋별 구분자로 표현을 분리한다.
- 앞뒤 공백과 빈 항목을 제거한다.
- 원래 순서와 중복, 수식어를 유지한다. ‘깊은 캐러멜’과 ‘긴 여운’은 각각 한 항목이다.
- 경계가 불분명한 문장은 한 항목으로 보존한다.
- 번역, 동의어 통합, 감각별 재분류는 적용하지 않는다.

### 5.3. CurationRating

`CurationRating`은 출처가 한 항목에 부여한 점수와 평가 척도를 담는다. 컵 노트에서 점수를 추정하지 않는다.

| 속성 | 타입 | 필수 여부 | 의미와 제약 |
| --- | --- | --- | --- |
| `label` | `str` | 필수 | 출처의 평가 항목명. 빈 문자열과 공백만 있는 값은 허용하지 않는다. |
| `value` | `Decimal` | 필수 | 평가 점수. `max_value` 이하여야 한다. |
| `min_value` | `Decimal` | 선택 | 척도의 최솟값. 확인할 수 없으면 `None`으로 둔다. |
| `max_value` | `Decimal` | 필수 | 척도의 최댓값 |

모든 수치는 유한해야 한다. 최솟값이 있으면 `min_value < max_value`와 `min_value ≤ value`를 모두 만족해야 한다.

예를 들어 출처가 산미를 3.5/5로만 표시하면 점수는 3.5, 최댓값은 5로 기록한다. 최솟값은 0이나 1로 추정하지 않는다.

산미 3/5와 6/10은 비율이 같아도 평가 기준이 다를 수 있다. 출처가 제공한 점수와 척도를 그대로 보존하고 공통 척도로 환산하지 않는다.

## 6. Purchase Information

### 6.1. PurchaseInfo

`PurchaseInfo`는 한 커피의 구매 경로와 판매 상태를 담는다. 판매처 이름과 유효한 판매 페이지 URL이 있으면 구매 옵션이 없어도 생성할 수 있다.

| 속성 | 타입 | 필수 여부 | 의미와 제약 |
| --- | --- | --- | --- |
| `retailer_name` | `str` | 필수 | 실제 판매처 이름. 판매처가 불분명하면 큐레이션 매체의 이름을 대신 쓰지 않는다. |
| `page_url` | `str` | 필수 | 판매 페이지 URL. 장바구니에 상품을 추가하는 링크는 제외한다. |
| `available` | `bool` | 선택 | 수집 시점의 상품 전체 판매 여부 |
| `options` | `list[PurchaseOption]` | 0개 이상 | 중량별 구매 조건 |

### 6.2. PurchaseOption

같은 판매 조건에 속하는 중량, 판매가, 통화를 한 옵션으로 묶는다. 단일 용량 상품도 세 값을 확인하면 옵션 하나를 생성한다.

| 속성 | 타입 | 필수 여부 | 값의 제약과 변환 규칙 |
| --- | --- | --- | --- |
| `weight_grams` | `int` | 필수 | 그램 단위의 양의 정수. 1kg은 1000으로 변환한다. 단위 추정과 반올림은 허용하지 않는다. |
| `price` | `Decimal` | 필수 | 실제 판매가. 할인 상품은 할인 적용 후 가격을 쓴다. 음수는 금지하며 0은 무료임을 확인한 경우만 허용한다. |
| `currency` | `str` | 필수 | 옵션별 또는 상품 공통 통화를 ISO 4217 알파벳 코드로 기록한다. 원화는 `KRW`다. |
| `available` | `bool` | 선택 | 수집 시점의 옵션별 판매 여부 |

**가격과 통화**

- 같은 옵션의 판매가가 자료마다 다르면 경고를 기록한다. 가격을 확정할 수 없는 옵션은 제외한다.
- 원본의 판매가와 통화를 보존하며 환율을 적용하지 않는다.

**판매 상태 판정 예시**

| 상품 전체 | 개별 옵션 | 수집 시점에 확인할 수 있는 내용 |
| --- | --- | --- |
| 판매 중 (`True`) | 품절 (`False`) | 해당 옵션은 구매할 수 없다. |
| 판매 중 (`True`) | 미확인 (`None`) | 중량과 가격은 안내할 수 있지만 해당 옵션의 구매 가능 여부는 확정할 수 없다. |

판매 상태는 수집 이후 달라질 수 있다.

## 7. Identity and Provenance

### 7.1. Data Source, Dataset and Snapshot

| 개념 | 의미 | 예시 |
| --- | --- | --- |
| 데이터 출처(Data Source) | 큐레이션 정보를 제공하는 외부 시스템 | Unspecialty |
| 데이터셋(Dataset) | 독립적으로 수집하고 갱신하는 범위 | 월픽, 상시 판매 상품 |
| 수집 방식(Collection Method) | 데이터를 가져오는 방법 | 목록 크롤링과 상세 API 조회의 조합 |
| 스냅샷(Snapshot) | 한 번의 수집으로 확보한 데이터셋의 상태 | 월픽 카탈로그와 선택한 카테고리의 상세 자료 |

- **데이터셋의 동일성** — 수집 범위가 같으면 수집 방식을 바꿔도 같은 데이터셋으로 관리한다.
- **최신 스냅샷** — 데이터셋별로 변환에 성공한 스냅샷 중 수집 시작 시각이 가장 늦은 것을 선택한다. 재처리해도 수집 시점은 바뀌지 않는다.

### 7.2. Coffee Identity

**`Coffee`의 식별 범위는 하나의 스냅샷이다.** Unspecialty 월픽의 판매 페이지 번호(`productNo`)와 가격표 내 상품 코드(`code`)가 같아도 다른 스냅샷에서는 다른 커피를 가리킬 수 있다.

| 상황 | 식별 규칙 |
| --- | --- |
| 한 페이지에서 여러 커피 판매 | 커피별로 `Coffee`를 생성하고 판매 URL을 공유한다. |
| 카탈로그와 상세 자료에 같은 항목 존재 | 외부 식별 정보를 대조해 하나의 `Coffee`로 구성한다. 월픽은 `productNo`와 `code`가 모두 일치해야 한다. |
| 같은 스냅샷 재처리 | 같은 원본 항목의 `coffee_id`를 유지하고 변환 결과를 갱신한다. |
| 다른 스냅샷에 같은 이름의 커피 존재 | 스냅샷마다 별도의 `Coffee`로 저장한다. |

### 7.3. Roastery Identity

같은 로스터리는 출처와 스냅샷에 관계없이 `roastery_id`를 공유한다. 여러 외부 표기가 한 로스터리를 가리킬 수 있다.

같은 표기도 데이터셋마다 뜻이 다를 수 있으므로 데이터셋별 규칙으로 외부 식별자를 추출하고 `(dataset_id, external_identifier)`로 `RoasteryMapping`을 조회한다.

| 식별 결과 | 처리 |
| --- | --- |
| 등록된 외부 식별자 | 해당 `Roastery`를 연결한다. |
| 미등록 외부 식별자 | `roastery = None`으로 두고 미등록 식별자를 경고로 기록한다. |
| 원본에 식별 정보 없음 | `roastery = None`으로 두고 정보 누락을 기록한다. |

매핑을 등록한 뒤에는 재수집 없이 기존 스냅샷을 재처리해 로스터리를 연결할 수 있다.

### 7.4. Data Provenance

| 구분 | 커피별로 추적할 정보 |
| --- | --- |
| 식별 | 스냅샷과 외부 식별 정보 |
| 원본 | 근거가 된 모든 파일의 경로와 원본 URL |
| 시각 | 파일별 데이터 생성 시각과 응답 수신 시각 |
| 인용 | 정보 제공자와 확인된 평가 작성자 |

한 스냅샷에서도 파일별 생성 시각은 다를 수 있다. 평가 작성자가 불분명하면 “Unspecialty에 실린 컵 노트”처럼 확인된 출처를 밝힌다.

## 8. Domain Rules in Practice

### 8.1. Data Validation

아래 사례는 명시한 조건 외의 필수 요건을 충족한다고 가정한다.

| 상황 | 판정 |
| --- | --- |
| 헤드라인과 수치 평가만 있고 판매 정보는 완전하다. | 큐레이션 요건을 충족하지 못해 `Coffee`를 저장하지 않는다. |
| 컵 노트가 있고 판매 링크만 있다. | 판매처를 확인할 수 없어 `purchase_info = None`으로 커피를 저장한다. |
| 판매처와 판매 링크는 있지만 출처가 가격을 제공하지 않거나 가격이 수집 범위 밖이다. | `PurchaseInfo`를 생성하고 `options`를 비워 둔다. |
| 가격을 제공하지만 원본 구조가 바뀌어 읽지 못했다. | 추출 오류를 기록한다. 가격 미제공으로 처리하지 않는다. |

데이터 요청 자체가 실패하면 수집 오류로 기록한다. 개별 객체의 유효성과 스냅샷 전체의 변환 성공 여부는 별도로 판단한다.

### 8.2. Relationship Preservation

데이터를 변환할 때 생산국과 가공 방식은 같은 구성 원두에, 중량·판매가·통화는 같은 구매 옵션에 속하도록 유지한다.

| 객체 | 원본 데이터 | 잘못된 조합 |
| --- | --- | --- |
| `BeanComponent` | 에티오피아 내추럴, 브라질 워시드 | 에티오피아 워시드 |
| `PurchaseOption` | 200g 10,000원, 500g 25,000원 | 500g 10,000원 |

속성별로 목록을 분리하면서 원두나 옵션과의 연결이 끊기면 원본에 없는 조합이 생길 수 있다.
