# Ingestion Application Architecture

## 1. Introduction and Goals

Ingestion Application은 Coffee Curation System의 검색에 필요한 데이터를 준비한다. 외부에서 커피 상품과 지식 데이터를 수집하고, 시스템 내부 데이터 모델에 맞게 가공한 뒤 검색용 데이터를 생성하여 Vector Database에 등록한다.

외부 데이터를 다시 수집하지 않고 전처리를 반복하거나, 가공된 데이터로 검색용 데이터를 재생성할 수 있도록 설계한다.

## 2. Architecture Constraints

| 항목 | 제약 및 설계 전제 |
| --- | --- |
| 실행 환경 | Python |
| 사용자 인터페이스 | Data Administrator가 명령어 기반 인터페이스(Command-Line Interface, CLI)로 데이터 처리 작업을 실행한다. |
| 실행 방식 | 배치 처리(Batch Processing) 방식으로 실행한다. 워크플로 오케스트레이션 프레임워크는 사용하지 않는다. |
| 원본 데이터 저장소 | 로컬 파일 시스템에 수집한 원본 데이터를 보존한다. |
| 기준 데이터 저장소 | PostgreSQL에 가공된 커피 상품 및 지식 데이터를 저장한다. |
| 검색용 데이터 저장소 | Weaviate에 검색 대상 텍스트, 메타데이터 및 임베딩 벡터를 저장한다. |
| 임베딩 | 외부 AI Model Service를 이용한다. 검색용 텍스트와 사용자 질의의 임베딩은 서로 비교 가능한 벡터 공간에 속해야 한다. 모델과 관련 설정을 변경할 때 Curation Backend의 검색 설정도 함께 검토한다. |
| 데이터 관리 | Ingestion Application이 커피 데이터의 변경을 전담한다. Curation Backend는 커피 데이터를 읽기만 한다. |

## 3. Solution Strategy

1. 데이터 처리 작업을 Collection, Transformation, Indexing의 세 파이프라인(Pipeline)으로 구분한다. 각 Pipeline은 독립적으로 실행할 수 있으며 다른 Pipeline을 직접 호출하지 않는다.

2. Collection과 Transformation은 처리 결과를 각각 Raw Data Store와 Coffee Database에 영속화(Persistence)한다. 이후 Pipeline은 저장된 데이터를 입력으로 사용한다. Indexing의 결과는 Curation Backend의 검색에 사용한다.

3. Coffee Database는 가공된 커피 정보의 기준 데이터 저장소(Source of Truth)이며, Vector Database는 재생성 가능한 검색용 파생 데이터(Derived Data)를 관리한다.

4. 전처리 규칙을 변경하면 보존된 원본 데이터로 Transformation과 Indexing을 다시 실행할 수 있다. 검색용 텍스트 구성, 문서 분할(Chunking) 전략 또는 임베딩 모델을 변경하면 Coffee Database의 기준 데이터로 재인덱싱(Reindexing)할 수 있다.

| Pipeline | 입력 | 출력 데이터 | 출력 저장소 |
| --- | --- | --- | --- |
| Collection | Coffee Data Sources의 외부 데이터 | 원본 데이터와 수집 메타데이터 | Raw Data Store |
| Transformation | 원본 데이터 | 내부 데이터 모델에 맞게 가공한 커피 상품 및 지식 데이터(기준 데이터) | Coffee Database |
| Indexing | 기준 데이터 | 검색용 텍스트, 메타데이터 및 임베딩 벡터(검색용 파생 데이터) | Vector Database |

이러한 구조는 부분 재실행을 지원하지만, 그 자체로 저장소 간 데이터 일관성이나 실험 재현성을 보장하지는 않는다.

## 4. Building Block View

### 4.1. Component Diagram

![Ingestion Components](diagrams/ingestion-components.png)

### 4.2. Decomposition Rationale

- **실행 제어와 개별 기능의 분리:** 각 Pipeline은 작업에 필요한 Component를 정해진 순서로 호출한다. 기능 Component는 개별 작업을 수행하며 다른 처리 단계의 실행 순서를 제어하지 않는다. CLI는 실행할 Pipeline을 호출하고 결과를 표시한다.

- **데이터 출처별 처리와 공통 처리의 분리:** 외부 데이터 출처의 접근 방식 변경은 Data Collection에서, 원본 데이터 형식의 변경은 Data Extraction에서 대응한다. 공통 정규화 및 검증 규칙의 변경은 Data Standardization에서 처리하도록 설계한다. 출처별 Collector와 Extractor 구현체는 각 Component 내부에서 관리한다.

- **저장소 접근의 분리:** Pipeline은 Repository를 통해 데이터를 저장하고 조회한다. 파일 경로 구성과 데이터베이스 접근 로직은 각 Repository에서 관리한다. Collection과 Transformation은 Raw Data Repository를, Transformation과 Indexing은 Coffee Data Repository를 공통으로 사용한다.

- **검색용 데이터 구성과 임베딩 생성의 분리:** Index Preparation은 검색 대상 텍스트와 메타데이터를 구성하고, Embedding Generator는 외부 모델 서비스를 호출한다. Vector Repository는 생성한 검색용 데이터를 등록하고 관리한다. 텍스트 구성 전략과 모델 호출 방식을 개별적으로 변경하고 테스트할 수 있도록 책임을 분리한다.

### 4.3. Contained Building Blocks

| Component | 책임 | 주요 기술 |
| --- | --- | --- |
| CLI | 명령어와 옵션을 해석하고 해당 Pipeline을 실행한다. 실행 결과와 오류를 표시한다. | Python, argparse |
| Collection Pipeline | 외부 데이터 수집 및 원본 저장 작업의 실행을 제어한다. | Python |
| Transformation Pipeline | 원본 데이터의 추출, 표준화 및 저장 작업의 실행을 제어한다. | Python |
| Indexing Pipeline | 기준 데이터 조회, 검색용 데이터 구성, 임베딩 생성 및 등록 작업의 실행을 제어한다. | Python |
| Data Collection | 데이터 출처별 수집 로직을 통해 원본 데이터를 획득한다. 원본 저장은 담당하지 않는다. | Python, HTTPX2 (초기에는 동기 API 사용) |
| Data Extraction | JSON, HTML 등 출처별 원본 데이터를 해석하고 필요한 커피 정보를 추출한다. | Python |
| Data Standardization | 추출한 데이터를 내부 데이터 모델에 맞게 정규화하고 검증한다. | Python, Pydantic |
| Index Preparation | 상품 및 지식 데이터를 검색 대상 텍스트와 메타데이터로 구성한다. 임베딩 생성과 저장은 담당하지 않는다. | Python |
| Embedding Generator | 외부 모델 서비스에 텍스트의 임베딩 생성을 요청하고 반환된 벡터를 제공한다. | Python, Model Provider SDK (TBD) |
| Raw Data Repository | 원본 데이터와 수집 메타데이터를 저장하고 조회한다. | Python, File I/O |
| Coffee Data Repository | 가공된 커피 상품 및 지식 데이터를 저장, 갱신 및 조회한다. | Python, SQLAlchemy ORM, Psycopg 3 |
| Vector Repository | 검색용 데이터를 등록, 조회, 갱신 및 삭제한다. 실제 검색 인덱스는 Weaviate가 구축한다. | Python, Weaviate Python Client v4 |

Coffee Data Repository는 객체 관계 매핑(Object-Relational Mapping, ORM)을 기본 데이터 접근 방식으로 사용한다. 세밀한 쿼리 제어가 필요하면 SQLAlchemy Core 또는 직접 작성한 SQL을 사용한다.

## 5. Runtime View

각 시나리오는 Pipeline의 정상 실행 흐름을 C4 Dynamic Diagram의 Collaboration Style로 표현한다. 다이어그램은 [workspace.dsl](workspace.dsl)에서 확인한다. 화살표의 번호는 호출 순서를 나타내며, 응답과 반환은 별도 관계로 표현하지 않는다. 실패 복구와 부분 실패 처리 정책은 아직 정의하지 않았다.

### 5.1. Data Collection

**실행 조건:** Data Administrator가 수집 명령을 실행한다.

![Data Collection Runtime](diagrams/data-collection-runtime.png)

**결과:** 원본 데이터와 수집 메타데이터를 Raw Data Store에 보존한다. 외부 시스템에 다시 접근하지 않고 가공할 수 있다.

### 5.2. Data Transformation

**실행 조건:** 가공할 원본 데이터가 Raw Data Store에 존재하며, Data Administrator가 가공 명령을 실행한다.

![Data Transformation Runtime](diagrams/data-transformation-runtime.png)

**결과:** 가공된 커피 상품 및 지식 데이터를 Coffee Database에 저장한다.

### 5.3. Data Indexing

**실행 조건:** 인덱싱할 기준 데이터가 Coffee Database에 존재하며, Data Administrator가 인덱싱 명령을 실행한다.

![Data Indexing Runtime](diagrams/data-indexing-runtime.png)

**결과:** 검색 대상 텍스트, 메타데이터 및 임베딩 벡터를 Vector Database에 등록하여 Curation Backend에서 검색할 수 있도록 한다.

## 6. Open Issues

| 항목 | 미결정 사항 |
| --- | --- |
| 데이터 수집 | 추가 데이터 출처, 출처별 수집 방식 및 원본 보존 허용 범위 |
| 원본 데이터 관리 | 디렉터리 구조, 수집 메타데이터, 데이터 버전 및 보존 정책 |
| 데이터 가공 | 상품·지식 데이터 모델, 추출 결과 형식, 정규화 규칙, 중복 및 검증 실패 처리 |
| 검색용 데이터 구성 | 검색 단위, 상품 텍스트 구성, 문서 분할 전략, 메타데이터 및 기준 데이터 참조 방식 |
| 임베딩 | 모델 제공 업체, 한국어 임베딩 모델, 벡터 차원, 배치 크기 및 호출 정책 |
| Vector Database | Collection 구조, 한국어 토큰화, 인덱스 설정 및 갱신 방식 |
| 데이터 일관성 | 저장소 간 동기화, 삭제 전파 및 재인덱싱 정책 |
| 실패 처리 | 부분 실패, 재시도, 재실행 및 복구 정책 |

