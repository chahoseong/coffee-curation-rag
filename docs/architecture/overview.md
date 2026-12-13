# Coffee Curation System — Architecture Overview

## 1. Introduction and Goals

### 1.1. Requirements Overview

Coffee Curation System은 커피 관련 지식과 상품 정보를 활용하여 사용자가 자신의 취향과 요구에 적합한 커피를 선택하도록 지원한다.

- 외부 커피 데이터 수집, 가공, 저장 및 관리
- 커피 관련 지식 질의응답
- 사용자 요구에 적합한 커피 상품 추천
- 커피 상품 비교 및 선택 지원

큐레이션 요청은 단일 질의(Single-turn) 단위로 처리한다.

### 1.2. Quality Goals

검색 증강 생성(Retrieval-Augmented Generation, RAG) 기술을 적용하고 검색 및 인덱싱 전략을 비교·검증할 수 있는 구조를 목표로 한다.

| 목표 | 설명 |
| --- | --- |
| 검색 품질 | 한국어 질의에 적합한 커피 정보를 검색한다. |
| 실험 가능성 | 의미 기반 검색(Dense Retrieval), 어휘 기반 검색(Lexical Retrieval), 하이브리드 검색(Hybrid Search)과 인덱싱 전략을 적용하고 비교할 수 있다. |
| 재처리 가능성 | 외부 데이터를 다시 수집하지 않고 데이터 가공 및 인덱싱을 반복할 수 있다. |

### 1.3. Stakeholders

| Stakeholder | Expectations |
| --- | --- |
| Coffee Consumer | 자신의 취향과 요구에 적합한 커피 정보와 상품 추천을 얻는다. |
| Data Administrator | 외부 커피 데이터를 수집하고 재처리하며 검색용 데이터를 갱신할 수 있다. |
| Developer | 데이터 처리 및 검색 전략을 독립적으로 변경하고 검증할 수 있다. |

## 2. Architecture Constraints

| Constraint | Description |
| --- | --- |
| Language | 한국어 데이터 처리, 검색 및 응답 생성을 지원해야 한다. |
| Data Usage | 외부 데이터의 수집, 보존 및 활용은 각 데이터 출처의 이용 조건을 준수해야 한다. |

## 3. Context and Scope

### 3.1. Business Context

![System Context](diagrams/system-context.png)

| 요소 | 유형 | 시스템과의 관계 |
| --- | --- | --- |
| Coffee Consumer | Person | 커피 정보를 질의하고 상품 추천을 요청한다. |
| Data Administrator | Person | 커피 데이터 수집 및 관리 작업을 실행한다. |
| Coffee Data Sources | External Software Systems | 커피 관련 지식과 상품 정보를 제공한다. |
| AI Model Service | External Software System | 텍스트 생성과 임베딩 기능을 제공한다. |

### 3.2. Technical Context

| 외부 시스템 | 연동 방식 |
| --- | --- |
| Coffee Data Sources | HTTP(S)를 통한 API 호출 및 웹 크롤링 |
| AI Model Service | 외부 모델 API 호출(HTTPS를 전제로 설계) |

## 4. Solution Strategy

- **데이터 준비와 큐레이션 분리:** 데이터 수집, 가공 및 인덱싱은 배치 처리(Batch Processing) 방식으로 실행하고, 큐레이션은 사용자 요청을 받아 처리한다. 실행 시점과 생명주기가 다르므로 두 애플리케이션을 독립적인 실행 단위로 구성한다.

- **클라이언트-서버 구조(Client-Server Architecture):** 사용자 인터페이스와 큐레이션 로직의 실행 경계를 분리한다. 명령어 기반 인터페이스(Command-Line Interface, CLI)를 사용하여 사용자 인터페이스의 구현 부담을 줄이고, 클라이언트와 독립적으로 Curation Backend를 개발하고 테스트할 수 있도록 구성한다.

- **목적별 데이터 저장소 분리:** 원본 데이터, 가공된 기준 데이터, 검색용 파생 데이터를 각각 저장한다. 원본 보존을 통해 데이터 가공을 반복하고, 기준 데이터로 검색용 데이터를 재생성할 수 있다. 검색 전용 저장소를 분리하여 기준 데이터 관리와 독립적으로 검색 기술 및 인덱싱 전략을 적용하고 비교할 수 있도록 구성한다.

- **외부 모델 서비스 이용:** 외부 모델 서비스를 이용하여 임베딩과 텍스트를 생성한다. 모델 실행 환경의 관리 부담을 줄이고 데이터 처리 및 검색 기능 개발에 집중한다.

- **한국어 검색 및 검색 기법 지원:** Vector Database는 한국어 형태소 분석, HNSW(Hierarchical Navigable Small World), BM25F 및 Hybrid Search를 지원하는 Weaviate로 구성한다.

## 5. Building Block View

### 5.1. Whitebox Overall System

![Containers](diagrams/containers.png)

| Container | 책임 | 주요 기술 |
| --- | --- | --- |
| CLI Client | 사용자 질의를 전달하고 큐레이션 응답을 표시한다. | Python |
| Curation Backend | 커피 데이터를 검색하고 단일 질의에 대한 응답을 생성한다. | Python, FastAPI |
| Ingestion Application | 외부 데이터를 수집, 가공, 저장 및 인덱싱한다. Data Administrator가 CLI로 직접 실행한다. | Python |
| Raw Data Store | 수집한 원본 데이터를 보존하고 재처리에 필요한 데이터를 제공한다. | Local File System |
| Coffee Database | 가공된 커피 상품 및 지식 데이터를 관리한다. | PostgreSQL |
| Vector Database | 검색 대상 텍스트, 메타데이터, 임베딩 벡터와 인덱스를 관리하고 검색 기능을 제공한다. | Weaviate |

#### Important Interfaces

CLI Client는 HTTP(S)를 통해 Curation Backend에 큐레이션을 요청하고 JSON 형식의 응답을 받는다. 로컬 루프백 통신에는 HTTP를, 외부 네트워크에 서비스를 제공할 때는 HTTPS를 사용한다.

Ingestion Application은 파일 입출력(File I/O)으로 Raw Data Store에 접근한다. Ingestion Application과 Curation Backend는 PostgreSQL Protocol로 Coffee Database에 접근하고, Weaviate의 공식 Python Client를 통해 gRPC와 HTTP로 Vector Database에 접근한다.

### 5.2. Building Blocks — Level 2

| Container | 상세 설계 |
| --- | --- |
| Ingestion Application | [Ingestion Application Architecture](ingestion-application.md)  |

## 6. Runtime View

### 6.1. Data Ingestion

Data Administrator는 수집, 가공, 인덱싱 작업을 각각 실행할 수 있다. 각 작업의 실행 조건, Component 간 상호작용 및 결과는 [Ingestion Application Architecture의 Runtime View](ingestion-application.md#5-runtime-view)를 참조한다.

### 6.2. Coffee Curation

Coffee Consumer가 CLI Client에서 단일 질의를 입력하면 CLI Client는 Curation Backend에 큐레이션을 요청한다. Curation Backend는 커피 데이터를 검색하고 AI Model Service를 이용하여 응답을 생성한 뒤 CLI Client에 반환한다.

Curation Backend는 Coffee Database와 Vector Database에 모두 접근할 수 있다. 모든 질의가 두 데이터베이스를 조회하거나 질의 임베딩을 생성해야 하는 것은 아니다.

## 7. Crosscutting Concepts

### 7.1. Data Management

![Data Lifecycle](diagrams/data-lifecycle.png)

외부 데이터를 수집하여 원본, 가공 데이터, 검색용 데이터로 관리하고 큐레이션에 활용하는 과정을 표현한다. 각 데이터 처리 작업과 큐레이션 요청은 서로 다른 시점에 실행할 수 있다.

| 저장소 | 데이터 역할 | Ingestion Application | Curation Backend |
| --- | --- | --- | --- |
| Raw Data Store | 수집 시점의 원본 데이터 | 읽기 / 쓰기 | 접근하지 않음 |
| Coffee Database | 가공된 커피 정보의 기준 데이터 저장소(Source of Truth) | 읽기 / 쓰기 | 읽기 |
| Vector Database | 재생성 가능한 검색용 파생 데이터(Derived Data) | 읽기 / 쓰기 | 검색 / 읽기 |

Ingestion Application이 커피 데이터의 변경을 전담한다. Curation Backend는 커피 데이터를 읽기만 한다. 표의 접근 범위는 논리적인 책임을 나타낸다.

Raw Data Store의 원본 데이터로 가공 데이터를 재생성하고, Coffee Database의 기준 데이터로 검색용 데이터를 재구축할 수 있도록 구성한다. 저장소 분리만으로 데이터 일관성과 실험 재현성이 보장되지는 않는다.

### 7.2. Embedding

![Embedding Workflow](diagrams/embedding-workflow.png)

Ingestion Application은 검색 대상 텍스트의 임베딩을 생성하여 Vector Database에 등록한다. 의미 기반 검색 시 Curation Backend는 사용자 질의의 임베딩을 생성하여 저장된 벡터와의 유사도를 기준으로 검색한다.

검색 대상 텍스트와 사용자 질의의 임베딩은 서로 비교 가능한 벡터 공간에 속해야 한다. 임베딩 모델이나 관련 설정을 변경할 때는 인덱싱과 검색 설정을 함께 검토하고 호환성을 유지한다.

## 8. Open Issues

| 항목 | 미해결 설계 문제 |
| --- | --- |
| 외부 시스템 | 추가 데이터 출처, AI Model Service 제공 업체 및 연동 인터페이스 |
| 데이터 관리 | 데이터 모델, 저장소 간 동기화 및 삭제 전파, 실패 복구 정책, 데이터베이스 접근 권한 |
| 검색 | 검색 단위, 임베딩 모델, 한국어 토큰화, 검색 및 인덱싱 전략 |
| 품질 요구사항 | 한국어 커피 데이터에 대한 검색 및 응답 품질의 평가 기준, 성능 요구사항 |
| Curation Backend | 검색 경로와 응답 생성 흐름, API 계약 |
| 배포 | 실행 환경과 운영 규모, 네트워크 구성, TLS 설정 |

Ingestion Application에 한정된 미해결 설계 문제는 [해당 설계 문서](ingestion-application.md#6-open-issues)에서 관리한다.
