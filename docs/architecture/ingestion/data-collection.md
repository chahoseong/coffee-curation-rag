# Data Collection Design

[Coffee Curation System](../overview.md) › [Ingestion Application](overview.md) › Data Collection

## 1. Introduction and Goals

Data Collection은 외부 플랫폼에서 커피 상품 정보와 큐레이션 설명을 담은 원본을 획득한다. **수집할 데이터 집합은 소스로 구분하고, 필요한 접근 방식은 소스별 수집기에서 조합한다.** 한 플랫폼의 제공 방식이 바뀌어도 다른 수집기와 공통 저장 절차에 미치는 영향을 줄이기 위해서다.

수집 단계에서는 요청한 원본을 빠짐없이 확보했는지 확인하는 데 필요한 만큼만 응답을 해석한다. 상품 속성의 정확성과 일관성 검증, 향미 표현 추출, 가격 단위 변환과 동일 상품 통합은 [Data Transformation](overview.md#52-data-transformation)에서 다룬다.

## 2. Design Concepts

### 2.1. Platform and Data Source

**Platform**은 데이터를 제공하는 서비스다. **Data Source**는 독립적으로 선택하고 보존하며 재처리할 데이터 집합이다. 소스 키는 `platform/source` 형식이다.

| Platform | Data Source | 탐색 범위 |
| --- | --- | --- |
| [Unspecialty](../../research/data-sources/unspecialty.md) | `unspecialty/wolpick` | 월픽의 열린 가격표에 속한 커피 분류와 상세 파일 |
| Unspecialty | `unspecialty/all-beans` | 전체 원두 카테고리에서 발견한 고유 상품 번호 전체 |
| [Bean Brothers](../../research/data-sources/bean-brothers.md) | `bean-brothers/shop` | 원두 카테고리에 등록된 판매 상품 중 수집 대상 단품 |

월픽과 전체 원두는 같은 상품을 포함할 수 있다. 두 목록은 공개 범위와 누락을 확인하는 기준이 달라 따로 수집한다. 두 소스의 활용 가치와 중복 범위는 [Data Source Selection](../../research/data-sources/source-selection.md#6-selection-results)에서 비교한다.

### 2.2. Collector and Data Access

**Collector**는 한 소스에서 무엇을 어떤 순서로 요청하고, 응답이 요청한 대상과 일치하는지 어떻게 확인할지 결정한다. **Data Access**는 HTTP 조회와 브라우저 조작처럼 여러 수집기가 공유하는 접근 기능을 제공한다.

전체 원두는 하나의 상품 번호로 상세 본문과 구매 조건을 확인한다. 수집기는 구매 옵션을 상품에 연결하고 같은 이미지 주소를 참조하는 여러 상품을 하나의 이미지 작업에 연결한다.

### 2.3. Collection Scope

소스가 정의한 탐색 경계와 이번 실행에서 선택한 범위를 `Scope`에 함께 기록한다.

- **소스 범위** (`source`): 소스의 탐색 경계 안에서 대상 전체를 처리한다. 특정 목록의 수집 완료만으로 플랫폼의 모든 상품을 수집했다고 볼 수 없다.
- **표본 범위** (`sample`): 표본을 지원하는 소스에서 상세 조회 대상을 제한한다. 웹 수집기는 목록을 먼저 탐색하고, 제외 대상과 표본 제한으로 건너뛴 상품을 구분한다.
- **추가 기능** (`features`): 어느 범위에서든 선택한 기능은 해당 실행의 완료 조건에 포함된다. 예를 들어 빈브라더스의 옵션별 가격은 `option-dom`을 선택한 경우에만 확인한다.

## 3. Solution Strategy

### 3.1. Source-specific Collection

각 소스는 탐색 경계, 지원 기능, 허용 주소 판별 함수와 수집 함수를 함께 선언한다. Collection Pipeline은 등록된 키로 이 선언을 찾아 같은 인터페이스로 실행한다. 웹 목록 순회처럼 여러 소스에서 동일한 절차는 공유하고, 상품 식별과 목록 해석 규칙은 해당 소스가 제공한다.

### 3.2. Composition of Access Methods

수집기는 앞선 응답을 검증한 뒤 다음 접근 방식을 결정한다. 예를 들어 상세 HTML에서 상품을 확인하면 브라우저에서 옵션을 선택할 수 있다. 추가 작업에 실패해도 먼저 획득한 HTML과 실패 사유를 함께 남길 수 있도록 작업을 나눈다.

### 3.3. Separation of Collection and Persistence

수집기는 작업을 발견하거나 결과를 얻을 때마다 이벤트를 반환한다. Collection Pipeline은 한 이벤트를 처리한 뒤 다음 이벤트를 요청한다. 덕분에 모든 응답을 메모리에 모으지 않고도 진행 상황과 원본을 순차적으로 기록할 수 있다. 파일 경로와 스냅샷 확정은 [Raw Data Repository](../storage/raw-data-store.md#6-data-lifecycle)가 담당한다.

## 4. Building Block View

### 4.1. Internal Structure

[Ingestion Application의 컴포넌트](overview.md#41-component-diagram) 중 Data Collection의 내부를 Registry, Source, Collector, Data Access로 나누어 표시했다. 화살표는 참조와 호출 방향을 나타낸다.

```mermaid
flowchart TB
    P["Collection Pipeline"] -->|소스 조회| R["Registry"]
    P -->|수집 함수 실행| C["Collector"]
    P -->|원본 저장 및 확정| W["Raw Data Repository"]
    R -->|키로 연결| S["Source"]
    S -->|수집 함수 지정| C
    C -->|외부 조회| A["Data Access"]
    A -->|API 및 웹 접근| E["Coffee Data Sources"]
```

### 4.2. Responsibilities

| 구성 요소 | 책임 |
| --- | --- |
| Collection Pipeline | 요청 범위 검증, 소스별 실행 제어, 이벤트 처리, 수집 결과 판정과 저장 요청 |
| Registry | 소스 키와 `Source` 선언의 명시적 연결 |
| Source | 수집 함수, 허용 주소 규칙, 탐색 경계, 표본 지원 여부, 추가 기능과 수집기 버전 정의 |
| Collector | 대상 발견, 요청 순서 결정, 응답 검증, 탐색 종료 근거 보고 |
| Data Access | 명시적 요청의 주소와 간격 검사, 외부 접근, 응답과 시도 이력 전달 |
| Raw Data Repository | 임시 기록, 원본과 메타데이터 검증, 스냅샷 확정 및 조회 |

### 4.3. Interfaces

[Registry](../../../src/coffee_curation/ingestion/registry.py)에 등록된 [Source](../../../src/coffee_curation/ingestion/contracts.py)의 `collect(access, scope)`는 [수집 이벤트](../../../src/coffee_curation/ingestion/models.py)를 순서대로 반환하는 함수다. Collection Pipeline은 해당 소스의 허용 주소 규칙을 적용한 `Access`와 실행 범위인 `Scope`를 전달한다.

접근에 성공하면 `Payload`로 원본 바이트, 표현 방식, 출처와 시도 이력을 전달한다. 수집기는 검증 결과를 이벤트에 담고, [Collection Pipeline](../../../src/coffee_curation/ingestion/pipeline.py)은 원본을 저장할 때 받은 식별자를 작업에 연결한다.

## 5. Runtime View

### 5.1. Collection Execution

Collection Pipeline은 한 실행에서 선택한 소스를 순서대로 처리한다. 아래는 **전체 원두에서 상품 하나의 렌더링된 상세 HTML과 구매 조건을 함께 수집하는 경우**다. 스냅샷 기록을 시작하고 목록에서 상품을 발견해 상세 작업을 등록한 시점부터 보여 준다.

```mermaid
sequenceDiagram
    participant P as Collection Pipeline
    participant C as Collector
    participant A as Data Access
    participant R as Raw Data Repository
    P->>C: 다음 이벤트 요청
    C->>A: 브라우저에서 상세 페이지 열기
    A-->>C: 원두 정보 응답과 렌더링된 화면
    C->>C: 주 상품 번호와 원두 카드 확인
    C->>A: 구매 옵션 선택 또는 품절 표시 확인
    A-->>C: 화면에 표시된 결과 또는 오류
    C-->>P: 상세 검증 성공 (Captured)
    P->>R: 상세 HTML 저장
    loop 구매 조건별 결과
        C-->>P: 작업 등록 (Discovered)
        C-->>P: Captured 또는 Failed
        P->>R: 결과 기록 및 원본 저장
    end
    loop 본문 첨부 주소별 한 번
        C-->>P: 이미지 작업 등록 (Discovered)
        C->>A: 이미지 HTTP 조회
        A-->>C: 원본 바이트 또는 오류
        C-->>P: Captured 또는 Failed
        P->>R: 결과 기록 및 원본 저장
    end
    C-->>P: 탐색 종료 (Finished)
    P->>R: 결과를 담은 Manifest로 확정 요청
    R-->>P: 확정된 스냅샷
```

수집기는 이벤트를 반환한 뒤 Pipeline이 다음 이벤트를 요청하면 실행을 이어 간다. 일부 구매 조건을 확인하지 못해도 확보한 상세 HTML은 보존하고 누락된 작업을 실패로 기록한다. 이때 소스의 수집 결과는 [6.3절](#63-collection-completeness) 기준에 따라 `partial`이다.

### 5.2. Source Discovery and Acquisition

| 소스 | 대상 발견과 대조 | 원본 획득 |
| --- | --- | --- |
| 월픽 (`unspecialty/wolpick`) | AI Data Feeder의 카탈로그에서 열린 커피 가격표를 찾는다. 여러 가격표가 공유하는 상세 파일은 한 번만 요청한다. | 상세 JSON 파일마다 카탈로그가 안내한 상품 수를 합산해 실제 수신한 건수와 대조한다. |
| 전체 원두 (`unspecialty/all-beans`) | 페이지 번호순으로 목록을 조회한다. 정상 목록 구조의 빈 페이지에서 종료하며 분류와 관계없이 상품 번호로 중복을 제거한다. | 정규 주소와 상세 영역, 원두 정보 응답의 상품 번호를 대조한다. 렌더링된 상세, 구매 조건과 본문에 직접 첨부된 이미지를 보존한다. |
| 빈브라더스 판매 상품 (`bean-brothers/shop`) | 상품명에 따른 세트 제외와 표본 제한을 적용하기 전에 고유 판매 번호 수를 카테고리 표시 총수와 대조한다. | 상세 HTML을 검증한다. 옵션 관찰을 선택하면 용량과 분쇄도 조합별로 표시 결과를 담은 DOM을 획득한다. |

### 5.3. Collection Event Processing

| 이벤트 | Collection Pipeline의 처리 |
| --- | --- |
| `Discovered` | 고유한 작업 키와 역할을 등록한다. 부모 키가 있으면 앞서 발견한 작업인지 확인한다. |
| `Captured` | 원본과 검증 결과를 받는다. 문제가 표시된 응답은 작업 실패로 기록하고 진단용 원본을 연결할 수 있다. **알려진 인증 정보 패턴이 검출되면 본문을 저장하지 않는다.** |
| `Failed` | 원본 없이 실패 사유와 전달받은 시도 이력을 남긴다. |
| `Excluded` | 수집 범위에서 제외한 이유를 기록한다. |
| `Finished` | 탐색 종료 근거, 관찰 수와 보고 수, 탐색 중 발견한 문제를 받는다. 이후 이벤트는 허용하지 않는다. |

- 한 작업은 한 번만 종결한다.
- **중복 등록이나 미등록 작업의 종결처럼 계약에 어긋나는 이벤트가 오면** 해당 소스의 이벤트 처리를 멈춘다.
- **마감 시 남아 있는 작업은** `interrupted`로 표시한다.

## 6. Crosscutting Concepts

### 6.1. Request Control

- **잠금과 간격**: 동일한 소스의 동시 실행은 소스별 잠금으로 막는다. 서로 다른 소스가 같은 호스트에 접근할 때는 호스트별 잠금과 다음 요청 가능 시각을 공유한다.
- **HTTP 요청 제한**: [Data Access](../../../src/coffee_curation/ingestion/access/)는 소스가 허용한 HTTPS 주소로 명시적 요청을 제한한다. 일시적인 HTTP 오류에는 제한된 재시도와 서버가 지정한 대기 시간을 적용하며, 인증 요구나 반복되는 요청 제한이 발생하면 해당 실행에서 호스트 접근을 중지한다.
- 브라우저는 Playwright로 격리된 세션을 연다. 전체 원두는 일시적인 화면 로딩 오류가 발생하면 해당 상품만 한 차례 더 시도한다. 브라우저가 자동으로 보내는 부가 요청에는 명시적 조회와 같은 간격을 보장하지 않는다.

### 6.2. Failure Handling

| 실패 범위 | 처리와 영향 |
| --- | --- |
| 개별 작업 | 실패한 작업과 원인을 기록한다. 실패한 상세에 의존하는 추가 조회는 건너뛰고 독립적인 상품을 계속 처리한다. |
| 소스 | 수집기 예외나 잘못된 이벤트가 발생하면 가능한 범위에서 현재 소스를 마감하고 다음 소스로 넘어간다. 잠금 충돌이나 소스 접근 철회로 시작하지 못한 소스는 스냅샷을 만들지 않고 `blocked`로 보고한다. |
| 실행 전체 | 사용자 중단 시 가능한 범위에서 현재 소스를 마감한다. 저장 실패나 확정 단계의 검증 오류가 발생하면 후속 소스를 시작하지 않는다. [미확정 자료 처리](../storage/raw-data-store.md#64-failure-recovery)는 저장소의 복구 규칙을 따른다. |

### 6.3. Collection Completeness

**탐색이 끝났는지와 발견한 작업이 성공했는지를 따로 확인한다.** 제공자가 총수를 제시하면 관찰 수와 대조한다. 총수가 없으면 해당 소스가 정한 링크 탐색 등의 종료 근거를 남긴다. 목록에서 발견한 상품 수와 보존한 원본 파일 수는 다를 수 있다.

실행을 시작해 스냅샷을 생성한 소스에 대해 Collection Pipeline은 아래 순서로 결과를 판정한다. 시작 전 잠금 충돌이나 소스 접근 철회로 막힌 소스는 스냅샷을 만들지 않고 `blocked`로 보고한다.

1. **`failed`**: 부모가 없는 시작 작업 중 성공한 작업이 없다.
2. **`partial`**: 시작 작업에 성공했지만 탐색이 끝나지 않았거나, 보고된 문제 또는 실패·중단 작업이 있다.
3. **`complete`**: 탐색을 마치고 요청 범위의 필수 원본을 모두 확보했다. 범위에 따라 의도적으로 제외한 작업은 완료를 막지 않는다.

월픽은 상세 파일별 건수가 다르면 전체 건수의 합이 일치해도 `partial`이다. 같은 건수 안에서 상품 구성이 달라졌는지, 코드가 중복되거나 상품명이 다른지는 가공 단계에서 확인한다.

전체 원두는 페이지가 표시하는 카드 로딩 결과를 확인한다. 원두 정보가 미등록이거나 필터 정보만 있어 카드가 없는 상품은 상세 본문으로 확인한다. 카드 로딩에 실패하거나, 표시할 카드가 비어 있거나, 구매 조건이나 본문 첨부 이미지를 놓치면 `partial`이다. 상품 전체에 품절 또는 판매 대기 표시가 있으면 그 문구를 기록하고 옵션 선택을 생략한다.

표본 수집의 `complete`는 선택한 표본에만 적용한다. 스냅샷을 기본 가공 입력으로 사용할 수 있는지는 [조회 규칙](../storage/raw-data-store.md#63-snapshot-retrieval)에서 결정한다.

### 6.4. Extensibility

| 변경 | 설계상 변경 범위 |
| --- | --- |
| 새 플랫폼 또는 독립적인 데이터 집합 추가 | 소스별 Collector와 Source를 정의하고 Registry에 연결한다. 기존 인터페이스를 사용할 수 있으면 Pipeline과 Repository를 유지한다. |
| 같은 집합의 탐색 절차나 상품 식별 방식 변경 | 소스 키를 유지하고 해당 Collector의 규칙과 버전을 갱신한다. |
| 기존 소스에 새로운 접근 방식 추가 | 공통 접근 기능은 Data Access에 두고 호출 순서와 검증은 해당 Collector에 둔다. 원본 표현 방식이 추가되면 [저장 형식의 호환성](../storage/raw-data-store.md#74-versioning-and-compatibility)도 검토한다. |
| 탐색과 식별에 영향이 없는 향미 표현 변경 | 해당 소스의 Data Extraction 규칙을 조정한다. |

새 수집기의 등록 절차는 [데이터 소스 추가 가이드](../../guides/ingestion/adding-data-sources.md#4-declaring-and-registering-a-source)에서 확인할 수 있다.
