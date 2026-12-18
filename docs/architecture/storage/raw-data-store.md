# Raw Data Store Architecture

[Coffee Curation System](../overview.md) › Raw Data Store

## 1. Introduction and Goals

Raw Data Store는 외부에서 획득한 원본과 수집 당시의 맥락을 보존한다. Transformation Pipeline은 스냅샷을 지정해 같은 원본을 반복해서 읽을 수 있다. 외부 플랫폼에서 상품이 사라지거나 응답 형식이 변경돼도 보존된 자료로 추출과 정규화를 다시 수행할 수 있다.

**스냅샷 확정 여부와 수집 성공 여부는 독립적이다.** 예를 들어 목록은 받았지만 일부 상세를 받지 못한 경우에도 확보한 원본과 누락 사유를 함께 확정할 수 있다. 이 스냅샷은 진단 목적으로 열 수 있으며 기본 가공 대상에서 제외된다.

## 2. Architecture Constraints

- 로컬 파일 시스템에 원본과 메타데이터를 함께 둔다. 임시 디렉터리와 확정 디렉터리는 같은 파일 시스템에 있어야 한다.
- [Ingestion Application](../ingestion/overview.md#43-contained-building-blocks)의 Raw Data Repository가 파일 경로 구성, 쓰기, 검증과 읽기를 담당한다. Curation Backend는 원본 저장소에 접근하지 않는다.
- 스냅샷의 검증과 조회에는 외부 연결이나 수집기가 필요하지 않다. 원본이 누락되거나 손상된 경우 조회 오류를 반환한다.

## 3. Solution Strategy

| 설계 선택 | 이유 |
| --- | --- |
| 소스별 스냅샷 | 한 실행에서 여러 소스를 수집해도 각 소스의 결과를 독립적으로 확정하고 재처리할 수 있다. |
| 원본 바이트와 Manifest 분리 | 원본을 재가공하지 않고도 출처, 수집 범위와 누락 사유를 확인할 수 있다. |
| 임시 기록 후 디렉터리 단위 확정 | 수집 도중에 다른 작업이 아직 검증하지 않은 원본을 읽는 일을 막는다. |
| 식별자 기반 조회 | 이후 수집 결과가 추가돼도 같은 스냅샷과 원본을 다시 지정할 수 있다. |

## 4. Data Model

### 4.1. Collection Run

Collection Run은 여러 소스를 함께 요청할 수 있는 한 번의 수집 실행이다. `run_id`로 소스별 결과를 묶는다. 한 소스가 시작 전에 차단되거나 저장에 실패하면 실행 결과에 해당 소스의 스냅샷 ID가 없을 수 있다.

### 4.2. Snapshot

Snapshot은 한 소스의 한 번의 수집 시도에 대한 기록이다. 고유한 `snapshot_id`로 식별하고 시작과 종료 시각을 기록한다. 수집하는 동안 외부 데이터가 바뀔 수 있으므로 같은 스냅샷에 속한 원본의 생성·수신 시각은 서로 다를 수 있다.

### 4.3. Manifest

확정된 스냅샷마다 Manifest가 하나 있다. Manifest는 실행과 소스, 수집 범위, 탐색 근거, 작업별 결과와 원본 목록을 연결한다. 실행 요약 파일 없이도 어떤 작업에서 어떤 원본을 얻었는지 확인할 수 있다.

### 4.4. Artifact

Artifact는 독립적으로 다시 읽을 수 있는 원본 한 건이다. 스냅샷 안에서 고유한 ID를 부여하고, 작업의 `artifact_id`로 참조한다. 상품 상세 HTML, 옵션 선택 결과, 본문 첨부 이미지는 각각 별도 Artifact다. 한 카탈로그 파일은 여러 상품을 포함해도 하나의 Artifact다.

### 4.5. Collection Task and Attempt

Collection Task는 목록 조회, 상품 상세 조회, 옵션 관찰처럼 결과를 따로 판정하는 작업이다. 같은 스냅샷의 앞선 작업을 부모로 참조할 수 있다. 예를 들어 목록에서 발견한 상품의 상세가 옵션 조회의 부모가 된다.

Attempt는 한 작업에서 접근을 시도한 이력이다. 재시도는 같은 작업에 속한다. 요청 전에 제외된 작업처럼 시도 이력이 없는 경우도 있다.

| 작업 상태 | 연결할 수 있는 원본 | 의미 |
| --- | --- | --- |
| `succeeded` | 1건 | 대상에 맞는 원본을 획득했다. |
| `failed` | 0건 또는 1건 | 획득이나 검증에 실패했다. 불완전한 응답을 진단용으로 보존할 수 있다. |
| `excluded` | 없음 | 수집 범위에서 제외한 이유를 기록했다. |
| `interrupted` | 없음 | 작업을 발견했으나 마감할 때까지 결과를 받지 못했다. |

### 4.6. Entity Relationships

확정된 스냅샷을 기준으로 한 논리 관계다. 한 실행에서 확정된 스냅샷이 하나도 없을 수 있다. 작업을 등록하기 전에 수집기가 실패하면 Manifest에 작업이 없을 수도 있다.

```mermaid
erDiagram
    Snapshot }o--|| CollectionRun : "실행에 속함"
    Snapshot ||--|| Manifest : "명세를 포함"
    Snapshot ||--o{ CollectionTask : "작업을 포함"
    CollectionTask ||--o{ Attempt : "시도를 기록"
    CollectionTask ||--o| Artifact : "원본을 참조"
```

## 5. Storage Structure

### 5.1. Storage Layout

```text
data/raw/
├── runs/<run_id>/result.json
└── <platform>/<source>/
    ├── staging/<snapshot_id>/
    └── snapshots/<snapshot_id>/
        ├── manifest.json
        ├── progress.jsonl
        └── artifacts/
            └── 000001.bin
```

`runs`에는 실행 요약을, 소스별 `snapshots`에는 확정된 자료를 둔다. 위 구조는 작업 이력과 원본이 있는 예다. `progress.jsonl`은 작업 등록과 종결을 순서대로 남기는 보조 기록이며, **조회할 때는 `manifest.json`을 기준으로 삼는다.**

실행과 스냅샷에는 각각 UUID를 사용한다. 원본 파일명은 스냅샷 안에서 순번으로 정하며, **외부 상품명이나 URL은 경로에 사용하지 않는다.**

### 5.2. Raw Data Representation

원본의 경계는 **어느 단계에서 무엇을 관찰했는지**에 따라 달라진다. 저장한 바이트는 가공 단계에서 해석하고, 획득 당시의 표현 방식을 함께 기록한다.

| 표현 방식 | 보존하는 내용 | 재사용할 때의 한계 |
| --- | --- | --- |
| `http-body` | HTTP 클라이언트가 압축을 해제한 뒤 문자 디코딩과 JSON·HTML 해석 전에 얻은 본문 바이트 | 전송 패킷이나 스크립트 실행 후 화면은 복원할 수 없다. |
| `tool-result` | 브라우저가 전달한 도구 결과 전체. 문자열은 UTF-8로 인코딩하고 객체는 JSON으로 직렬화한다. | 도구가 생략한 정보나 도구 내부의 HTTP 응답은 복원할 수 없다. |
| `rendered-dom` | 옵션 선택 결과 등 관찰 대상 DOM 부분을 UTF-8 HTML로 직렬화한 값 | 선택 조건은 메타데이터와 함께 읽는다. 페이지 전체 상태나 이후 상호작용까지 재현할 수는 없다. |

### 5.3. Metadata

- **스냅샷**: 소스 키, 실행과 스냅샷 ID, 수집기 버전, 시작과 종료 시각, 요청 범위, 탐색 근거와 결과를 기록한다.
- **작업**: 작업 키와 부모, 대상 참조, 상태와 사유, 연결된 원본 ID를 기록한다. 시도 이력에는 순서, 시각, 결과와 다음 시도까지의 대기 시간을 남긴다.
- **원본**: 표현 방식과 접근 수단, 미디어 유형, 상대 경로, 크기와 SHA-256을 기록한다. 제공자가 명시한 생성 시각은 수신 시각과 구별한다. 생성 시각을 알 수 없으면 비워 둔다.

접근 수단에 따라 출처 정보도 달라진다.

- **HTTP**: 요청과 최종 URL 및 상태를 남긴다.
- 이전 수집기가 기록한 WebMCP 결과는 기존 `tool-result` 형식으로 읽을 수 있다.
- **DOM 관찰**: 옵션 조합과 화면 표시 결과를 남긴다.

필드별 형식과 참조 제약은 [저장 모델](../../../src/coffee_curation/ingestion/models.py)에 정의한다.

## 6. Data Lifecycle

### 6.1. Snapshot Creation

Collection Pipeline이 소스 잠금을 얻으면 [Raw Data Repository](../../../src/coffee_curation/ingestion/repository.py)는 새 스냅샷 ID를 발급하고 `staging` 아래에 기록을 시작한다. 작업을 발견하거나 종결할 때 진행 이력을 남긴다. 원본마다 크기와 SHA-256을 계산하고 임시 파일에 쓴 뒤 지정된 파일명으로 교체한다.

### 6.2. Snapshot Finalization

1. Collection Pipeline이 [수집 결과](../ingestion/data-collection.md#63-collection-completeness)를 판정하고 Manifest를 구성한다. 작업 키와 참조, 상태별 합계 및 탐색 결과의 일관성을 검사한다.
2. Raw Data Repository가 소스와 스냅샷 ID를 대조하고 원본 파일 목록, 크기와 해시를 검증한다.
3. 검증이 끝나면 `manifest.json`을 기록한다. 대상 경로가 존재하지 않는지 확인하고 임시 디렉터리를 같은 파일 시스템의 `snapshots/<snapshot_id>`로 원자적으로 이동한다. 이때부터 조회할 수 있다.

수집 결과가 `complete`, `partial`, `failed` 중 어느 것이든 위 절차로 확정할 수 있다. 실행 요약은 소스별 처리가 끝난 뒤 별도로 저장한다. 요약 파일의 기록에 실패해도 이미 확정한 스냅샷은 유지된다.

### 6.3. Snapshot Retrieval

가공 단계에서는 `select(source)`로 검증된 스냅샷과 건너뛴 후보의 사유를 받는다. 전체 범위 완료본을 `finished_at` 내림차순으로 검토하며 동률이면 더 큰 스냅샷 UUID를 먼저 확인한다. Manifest가 손상돼 시각을 읽을 수 없는 항목은 별도로 기록한다. 표본, 불완전한 결과, 기한이 지난 원본, 무결성 검사 실패본은 건너뛴다. 후보가 없으면 `NoUsableSnapshot`으로 사유를 전달한다.

`select(source, snapshot_id)`는 소스와 지정한 ID를 대조하고 실패 시 다른 원본으로 대체하지 않는다. 모든 조회는 저장된 수집기 버전의 완료 기준을 유지한다.

`list`로 목록을 확인하고 `open`으로 특정 ID를 직접 열 수도 있다. `open`은 먼저 `verify`로 저장 형식과 원본 무결성을 확인하고 아래 조건을 적용한다.

| 조회 조건 | 열 수 있는 스냅샷 |
| --- | --- |
| 기본 | `source` 범위에서 `complete`인 스냅샷 |
| `allow_sample=True` | 기본 범위와 `complete`인 표본 |
| `diagnostic=True` | 표본과 `partial`, `failed`를 포함한 모든 검증 통과본 |

검증을 통과한 스냅샷에서는 Manifest로 작업과 원본의 관계를 확인하고 `read(artifact_id)`로 바이트를 읽는다. **소스에 접근 철회(`REVOKED`) 표시가 있거나 기존 스냅샷의 보존 기한이 지났으면 진단 목적의 본문 조회도 차단한다.**

### 6.4. Failure Recovery

장애가 발생하면 디렉터리 이동을 마쳤는지 먼저 확인한다. 아래 흐름은 디스크에 스냅샷을 저장하는 실행을 기준으로 한다.

```mermaid
flowchart TB
    S["Staging"] -->|마감 요청| V["Verification"]
    V -->|검증 통과| M["Manifest"]
    M -->|기록 후 디렉터리 이동 성공| F["Finalized"]
    S -->|강제 종료| U["Uncommitted"]
    V -->|검증 실패| U
    M -->|기록 또는 이동 실패| U
```

- **확정 전 중단**: 사용자 중단을 처리할 수 있으면 미종결 작업을 표시하고 마감을 시도한다. 강제 종료나 검증 실패로 `staging`에 남은 자료는 조회하지 않는다. 다음 실행은 소스 잠금을 얻은 뒤 남아 있는 경로를 보고하며 자동으로 승격하지 않는다.
- **확정 후 누락 발견**: 누락을 보충하려면 새 스냅샷으로 수집한다. 과거 목록과 나중에 얻은 상세를 한 스냅샷에 섞지 않는다.
- **실행 요약 유실**: 확정된 Manifest의 `run_id`로 같은 실행에 속한 스냅샷을 찾을 수 있다. 시작 전에 차단된 소스처럼 스냅샷이 없는 결과까지 복원할 수는 없다.

## 7. Crosscutting Concepts

### 7.1. Immutability

Repository는 확정한 스냅샷의 본문과 Manifest를 갱신하지 않는다. 같은 소스를 다시 수집하면 새 ID를 부여한다. 본문 해시가 같더라도 획득 시각이나 선택 조건이 다르면 각각의 관찰 기록을 유지한다.

### 7.2. Data Integrity

- Manifest의 식별자가 저장 경로와 일치해야 한다.
- 원본 경로는 스냅샷 내부의 지정된 상대 경로로 제한하며, **상위 경로 이동과 링크를 통한 경로 변경을 거부한다.**
- 전체 검증에서는 예상한 파일 목록을 대조하고, **개별 원본을 읽을 때도 크기와 SHA-256을 다시 검사한다.**
- 이 검사는 Manifest를 기준으로 본문의 손상을 탐지한다. **외부 제공자의 신원이나 데이터의 진위까지 증명하지는 않는다.**

### 7.3. Traceability

가공 결과가 참조한 원본은 스냅샷 ID와 원본 ID의 조합으로 식별한다. Manifest에서 해당 원본에 연결된 작업과 부모를 따라가면 어떤 목록에서 상품을 발견했고 어떤 조건으로 상세를 조회했는지 확인할 수 있다. 소스와 실행 ID는 같은 실행에서 얻은 다른 스냅샷을 찾는 데 사용한다.

### 7.4. Versioning and Compatibility

`manifest_version`은 저장 형식의 버전이고 `collector_version`은 소스별 획득 절차의 버전이다.

- 필드 구조나 원본 표현 방식이 달라질 때는 기존 Manifest를 계속 읽을 수 있는지 검토한다.
- **지원하지 않는 저장 버전은** 조회 시 거부한다.
- **수집기 변경만으로** 이전 스냅샷을 다시 쓰지 않는다.

## 8. Open Issues

로컬 저장 장치가 손상될 때를 대비해 스냅샷과 실행 요약을 어느 단위로 백업하고, 복원 후 두 기록의 일관성을 어떻게 확인할지 정해야 한다.
