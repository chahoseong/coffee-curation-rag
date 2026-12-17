# Ingestion Application Architecture

[Coffee Curation System](../overview.md) › Ingestion Application

## 1. Introduction and Goals

### 1.1. Responsibilities

Ingestion Application은 Coffee Curation System의 검색에 필요한 데이터를 준비한다. 외부에서 커피 상품과 지식 데이터를 수집하고, 시스템 내부 데이터 모델에 맞게 가공한 뒤 검색용 데이터를 생성하여 Vector Database에 등록한다.

Data Administrator는 각 작업의 입력을 선택하고 실행한다. 사용자 질의에 대한 검색과 응답 생성은 Curation Backend가 담당한다.

### 1.2. Quality Goals

| 목표 | 설계 기준 |
| --- | --- |
| Reprocessability | 외부에 다시 접근하지 않고 스냅샷에서 가공을 반복하거나 기준 데이터에서 검색용 데이터를 재생성할 수 있다. |
| Modifiability | 한 소스의 탐색 절차나 접근 방식이 바뀌어도 다른 소스의 수집과 공통 저장 규칙을 유지할 수 있다. |
| Fault Isolation | 개별 상품이나 소스의 실패를 구분하고, 공통 저장소를 사용할 수 있는 동안 독립적인 작업을 계속할 수 있다. |
| Traceability | 가공에 사용한 원본을 수집 실행, 소스, 스냅샷과 개별 획득 작업까지 거슬러 확인할 수 있다. |

## 2. Architecture Constraints

| 항목 | 제약 및 설계 전제 |
| --- | --- |
| 실행 환경 | Python |
| 사용자 인터페이스 | Data Administrator가 명령어 기반 인터페이스(Command-Line Interface, CLI)로 데이터 처리 작업을 실행한다. |
| 실행 방식 | 배치 처리(Batch Processing) 방식으로 실행한다. 워크플로 오케스트레이션 프레임워크는 사용하지 않는다. |
| 원본 데이터 저장소 (Raw Data Store) | 로컬 파일 시스템에 수집한 원본 데이터를 보존한다. |
| 기준 데이터 저장소 (Coffee Database) | PostgreSQL에 가공된 커피 상품 및 지식 데이터를 저장한다. |
| 검색용 데이터 저장소 (Vector Database) | Weaviate에 검색 대상 텍스트, 메타데이터 및 임베딩 벡터를 저장한다. |
| 임베딩 | 외부 AI Model Service를 이용한다. 검색용 텍스트와 사용자 질의의 임베딩은 서로 비교 가능한 벡터 공간에 속해야 한다. **모델과 관련 설정을 변경할 때 Curation Backend의 검색 설정도 함께 검토한다.** |
| 데이터 관리 | Ingestion Application이 커피 데이터의 변경을 전담한다. Curation Backend는 커피 데이터를 읽기만 한다. |

## 3. Solution Strategy

Collection, Transformation, Indexing은 서로 직접 호출하지 않는다. 각 파이프라인은 결과를 저장하고, 다음 파이프라인은 저장된 데이터를 입력으로 선택한다.

| Pipeline | 입력 | 출력 데이터 | 출력 저장소 |
| --- | --- | --- | --- |
| Collection | Coffee Data Sources의 외부 데이터 | 원본 데이터와 수집 메타데이터 | Raw Data Store |
| Transformation | 원본 데이터 | 내부 데이터 모델에 맞게 가공한 커피 상품 및 지식 데이터(기준 데이터) | Coffee Database |
| Indexing | 기준 데이터 | 검색용 텍스트, 메타데이터 및 임베딩 벡터(검색용 파생 데이터) | Vector Database |

- **전처리 규칙이 바뀌면** 같은 스냅샷에서 Transformation과 Indexing을 다시 실행한다.
- **문서 분할 전략이나 임베딩 모델만 바뀌면** Coffee Database의 기준 데이터로 Indexing만 다시 실행한다.
- 저장소 사이의 변경 전파와 실험에 사용한 입력의 식별은 별도로 관리해야 한다.

## 4. Building Block View

### 4.1. Component Diagram

![Ingestion Application 내부 컴포넌트와 외부 저장소·시스템 호출 관계](../diagrams/ingestion-components.png)

### 4.2. Decomposition Rationale

- **실행 제어**: CLI는 명령에 맞는 파이프라인을 호출하고 결과를 표시한다. 각 파이프라인은 개별 기능을 담당하는 컴포넌트의 호출 순서를 제어한다.
- **출처별 처리와 공통 처리**: 외부 접근과 대상 식별 규칙은 Data Collection에서, 원본의 정보 추출 규칙은 Data Extraction에서 관리한다. Data Standardization은 여러 출처에 공통으로 적용하는 정규화와 검증을 담당한다.
- **저장소 접근**: 파일 경로 구성과 데이터베이스 접근 로직은 각 Repository에서 관리한다. Collection과 Transformation은 Raw Data Repository를, Transformation과 Indexing은 Coffee Data Repository를 공유한다.
- **검색용 데이터 구성과 임베딩 생성**: Index Preparation은 텍스트와 메타데이터를 구성하고 Embedding Generator는 모델을 호출한다. 두 전략을 독립적으로 변경할 수 있도록 나누고, 검색용 데이터 등록은 Vector Repository에 맡긴다.

### 4.3. Contained Building Blocks

| Component | 책임 | 주요 기술 |
| --- | --- | --- |
| CLI | 명령어와 옵션을 해석하고 해당 파이프라인을 실행한다. 실행 결과와 오류를 표시한다. | Python, argparse |
| Collection Pipeline | 외부 데이터 수집 및 원본 저장 작업의 실행을 제어한다. | Python |
| Transformation Pipeline | 원본 데이터의 추출, 표준화 및 저장 작업의 실행을 제어한다. | Python |
| Indexing Pipeline | 기준 데이터 조회, 검색용 데이터 구성, 임베딩 생성 및 등록 작업의 실행을 제어한다. | Python |
| Data Collection | 소스별 탐색 규칙에 따라 외부 데이터를 획득하고 수집 이벤트를 반환한다. | Python, HTTPX2 |
| Data Extraction | JSON, HTML 등 출처별 원본 데이터를 해석하고 필요한 커피 정보를 추출한다. | Python |
| Data Standardization | 추출한 데이터를 내부 데이터 모델에 맞게 정규화하고 검증한다. | Python, Pydantic |
| Index Preparation | 상품 및 지식 데이터를 검색 대상 텍스트와 메타데이터로 구성한다. 임베딩 생성과 저장은 담당하지 않는다. | Python |
| Embedding Generator | 외부 모델 서비스에 텍스트의 임베딩 생성을 요청하고 반환된 벡터를 제공한다. | Python, Model Provider SDK (TBD) |
| Raw Data Repository | 원본 데이터와 수집 메타데이터를 저장하고 조회한다. | Python, File I/O |
| Coffee Data Repository | 가공된 커피 상품 및 지식 데이터를 저장, 갱신 및 조회한다. | Python, SQLAlchemy ORM, Psycopg 3 |
| Vector Repository | 검색용 데이터를 등록, 조회, 갱신 및 삭제한다. 실제 검색 인덱스는 Weaviate가 구축한다. | Python, Weaviate Python Client v4 |

Coffee Data Repository는 객체 관계 매핑(Object-Relational Mapping, ORM)을 기본 데이터 접근 방식으로 사용한다. 세밀한 쿼리 제어가 필요하면 SQLAlchemy Core 또는 직접 작성한 SQL을 사용한다.

### 4.4. Detailed Design

| 문서 | 다루는 설계 |
| --- | --- |
| [Data Collection Design](data-collection.md) | 소스 선택, 접근 방식 조합, 이벤트 처리와 수집 완료 판정 |
| [Raw Data Store Architecture](../storage/raw-data-store.md) | Raw Data Repository가 사용하는 저장 구조, 스냅샷 확정과 재조회 규칙 |

## 5. Runtime View

아래 다이어그램은 정상 실행 흐름만 표시하며 반복 호출은 한 번으로 요약하고 응답은 생략한다.

### 5.1. Data Collection

Data Administrator가 수집할 소스와 범위를 선택한다. Collection Pipeline은 소스별로 Data Collection에 수집을 요청하고, 반환된 원본과 수집 메타데이터를 Raw Data Repository에 전달한다.

![Data Collection 파이프라인 실행 흐름](../diagrams/data-collection-runtime.png)

소스마다 스냅샷을 독립적으로 확정한다. [수집 범위 충족 여부](data-collection.md#63-collection-completeness)는 스냅샷에 기록하며, 이후 가공 단계에서 [조회 조건](../storage/raw-data-store.md#63-snapshot-retrieval)에 따라 입력을 선택한다.

### 5.2. Data Transformation

Data Administrator가 가공할 스냅샷을 지정한다. Transformation Pipeline은 Raw Data Repository에서 원본을 읽어 Data Extraction에 출처별 정보 추출을 요청하고, 이어서 Data Standardization에 추출 결과의 정규화와 검증을 요청한다. 마지막으로 Coffee Data Repository를 통해 가공된 상품과 지식 데이터를 Coffee Database에 저장한다.

![Data Transformation 파이프라인 실행 흐름](../diagrams/data-transformation-runtime.png)

### 5.3. Data Indexing

Data Administrator가 인덱싱할 기준 데이터를 선택한다. Indexing Pipeline은 Coffee Data Repository에서 기준 데이터를 읽어 Index Preparation에 검색용 텍스트와 메타데이터 구성을 요청하고, Embedding Generator를 통해 외부 모델 서비스에서 벡터를 생성한다. 마지막으로 Vector Repository를 통해 텍스트, 메타데이터와 벡터를 Vector Database에 등록한다.

![Data Indexing 파이프라인 실행 흐름](../diagrams/data-indexing-runtime.png)

등록된 검색용 데이터는 Curation Backend가 사용자 질의 검색에 사용한다.

## 6. Open Issues

| 항목 | 미결정 사항 |
| --- | --- |
| 데이터 가공 | 상품·지식 데이터 모델, 추출 결과 형식, 정규화 규칙, 중복 및 검증 실패 처리 |
| 검색용 데이터 구성 | 검색 단위, 상품 텍스트 구성, 문서 분할 전략, 메타데이터 및 기준 데이터 참조 방식 |
| 임베딩 | 배치 크기와 외부 모델 호출 실패 처리 방식 |
| Vector Database | 컬렉션 구조, 한국어 토큰화, 인덱스 설정 및 갱신 방식 |
| 재실행 | 가공과 인덱싱 중 일부만 저장된 경우의 재시도 범위와 중복 반영 방지 방법 |

