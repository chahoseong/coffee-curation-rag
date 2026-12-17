# Coffee Curation System — Architecture Overview

## 1. Introduction and Goals

### 1.1. Requirements Overview

Coffee Curation System은 커피 관련 지식과 상품 정보를 활용하여 사용자가 자신의 취향과 요구에 적합한 커피를 선택하도록 지원한다.

- 외부 플랫폼의 커피 상품 정보와 큐레이션 데이터 수집, 가공, 저장 및 관리
- 커피 관련 지식 질의응답
- 사용자 요구에 적합한 커피 상품 추천
- 커피 상품 비교 및 선택 지원

큐레이션 요청은 단일 질의(Single-turn) 단위로 처리한다.

### 1.2. Quality Goals

| 목표 | 설명 |
| --- | --- |
| 검색 적합성 | 사용자의 한국어 질의와 의도에 부합하는 커피 지식과 상품 정보를 검색한다. |
| 응답 근거성 | 검색한 정보에 근거해 답변하고, 근거가 부족한 내용은 단정하지 않는다. |
| 추천 적합성 | 사용자의 취향과 요구 조건에 맞는 커피 상품을 추천하고 그 이유를 설명한다. |
| 실험 가능성 | 데이터 수집·가공과 독립적으로 검색 및 인덱싱 전략을 변경하고 결과를 비교·검증할 수 있다. |

### 1.3. Stakeholders

| 이해관계자 | 기대 사항 |
| --- | --- |
| Coffee Consumer | 자신의 취향과 요구에 적합한 커피 정보와 상품 추천을 얻는다. |
| Data Administrator | 외부 커피 데이터를 수집하고 재처리하며 검색용 데이터를 갱신할 수 있다. |
| Developer | 데이터 처리 및 검색 전략을 독립적으로 변경하고 검증할 수 있다. |

## 2. Architecture Constraints

- **지원 언어:** 한국어 데이터 처리, 검색 및 응답 생성을 지원해야 한다.
- **큐레이션 데이터 확보:** 자체적인 전문 시음 평가와 큐레이션 데이터 생산이 어려우므로 국내 커피 큐레이션 플랫폼에서 제공하는 상품 정보와 평가 데이터를 활용한다.
- **AI 모델 실행 환경:** 자체 모델 실행 인프라를 구축하지 않고 클라우드 AI 모델 서비스를 통해 임베딩과 텍스트를 생성한다.

## 3. Context and Scope

### 3.1. Business Context

![Coffee Curation System Context](diagrams/system-context.png)

| 요소 | 유형 | 시스템과의 관계 |
| --- | --- | --- |
| Coffee Consumer | Person | 커피 정보를 질의하고 상품 추천을 요청한다. |
| Data Administrator | Person | 커피 데이터 수집 및 관리 작업을 실행한다. |
| Coffee Data Sources | External Software Systems | 커피 관련 지식과 상품 정보를 제공한다. |
| AI Model Service | External Software System | 텍스트 생성과 임베딩 기능을 제공한다. |

### 3.2. Technical Context

| 외부 시스템 | 연동 방식 |
| --- | --- |
| Coffee Data Sources | HTTPS로 API와 웹 페이지를 조회한다. 소스에 따라 브라우저에서 WebMCP 도구를 호출하거나 옵션 선택 결과를 관찰한다. |
| AI Model Service | HTTPS로 텍스트 생성과 임베딩을 요청한다. |

## 4. Solution Strategy

- **RAG 기반 응답 생성** — 검색 증강 생성(Retrieval-Augmented Generation, RAG)을 적용한다. Curation Backend는 사용자 질의와 관련된 커피 지식과 상품 정보를 검색하고, 언어 모델은 이 정보를 근거로 답변을 생성한다.
- **사용자 요구 기반 상품 추천** — 상품 특성과 구매 정보를 전문가의 시음 평가, 향미 표현, 큐레이션 설명과 함께 검토한다. 사용자의 취향과 구매 조건에 맞는 상품을 선정하고 어떤 특성이 요청에 부합하는지 설명한다.
- **한국어 검색과 검색 전략 비교** — Weaviate에서 의미 기반 검색(Dense Retrieval), 어휘 기반 검색(Lexical Retrieval), 하이브리드 검색(Hybrid Search)을 적용한다. 각 방식이 한국어 질의의 의도에 얼마나 적합한 결과를 반환하는지 비교한다.
- **데이터 준비와 큐레이션 분리** — 수집, 가공, 인덱싱은 배치로 실행하고 큐레이션은 사용자 요청에 따라 실행한다. 두 작업의 실행 시점과 생명주기가 달라 각각 독립된 애플리케이션으로 구성한다.
- **목적별 저장소 분리** — 원본, 가공된 기준 데이터, 검색용 데이터를 각각 별도의 저장소에서 관리한다. 원본으로 가공을 반복하고, 같은 기준 데이터로 검색용 데이터를 재생성해 검색 및 인덱싱 전략을 비교한다.
- **클라이언트와 서버 분리** — CLI Client는 질의 입력과 응답 표시에 집중한다. Curation Backend의 검색과 응답 생성 로직은 클라이언트와 독립적으로 개발하고 검증할 수 있다.

## 5. Building Block View

### 5.1. Whitebox Overall System

![Coffee Curation System Containers](diagrams/containers.png)

| Container | 책임 | 주요 기술 |
| --- | --- | --- |
| CLI Client | 사용자 질의를 전달하고 큐레이션 응답을 표시한다. | Python |
| Curation Backend | 커피 데이터를 검색하고 단일 질의에 대한 응답을 생성한다. | Python, FastAPI |
| Ingestion Application | 외부 데이터를 수집, 가공, 저장 및 인덱싱한다. Data Administrator가 CLI로 직접 실행한다. | Python |
| Raw Data Store | 수집한 원본 데이터를 보존하고 재처리에 필요한 데이터를 제공한다. | Local File System |
| Coffee Database | 가공된 커피 상품 및 지식 데이터를 관리한다. | PostgreSQL |
| Vector Database | 검색 대상 텍스트, 메타데이터, 임베딩 벡터와 인덱스를 관리하고 검색 기능을 제공한다. | Weaviate |

#### Important Interfaces

| 호출 주체 | 대상 | 프로토콜 및 조건 |
| --- | --- | --- |
| CLI Client | Curation Backend | HTTP(S) / JSON. 로컬 루프백 통신은 HTTP, 외부 네트워크 제공 시 HTTPS 사용 |
| Ingestion Application | Raw Data Store | 파일 입출력(File I/O) |
| Ingestion Application, Curation Backend | Coffee Database | PostgreSQL Protocol |
| Ingestion Application, Curation Backend | Vector Database | gRPC / HTTP (Weaviate 공식 Python Client) |

### 5.2. Building Blocks — Level 2

| Container | 상세 설계 |
| --- | --- |
| [Ingestion Application](ingestion/overview.md) | 수집·가공·인덱싱 파이프라인의 책임과 실행 흐름 |
| [Raw Data Store](storage/raw-data-store.md) | 원본과 메타데이터의 관계, 스냅샷 확정 및 오프라인 조회 |

## 6. Runtime View

### 6.1. Data Ingestion

Data Administrator는 [Ingestion Application](ingestion/overview.md#5-runtime-view)에서 수집, 가공, 인덱싱을 각각 실행한다. 수집은 소스별 스냅샷을 Raw Data Store에 남긴다. 가공은 선택한 스냅샷을 읽어 Coffee Database의 기준 데이터를 갱신한다. 인덱싱은 이 기준 데이터로 검색용 데이터를 만들어 Vector Database에 등록한다.

### 6.2. Coffee Curation

Coffee Consumer가 CLI Client에서 단일 질의를 입력하면 CLI Client는 Curation Backend에 큐레이션을 요청한다. Curation Backend는 커피 데이터를 검색하고 AI Model Service를 이용하여 응답을 생성한 뒤 CLI Client에 반환한다.

Curation Backend는 Coffee Database와 Vector Database에 모두 접근할 수 있다. 모든 질의가 두 데이터베이스를 조회하거나 질의 임베딩을 생성해야 하는 것은 아니다.

## 7. Crosscutting Concepts

### 7.1. Data Management

![Data Lifecycle](diagrams/data-lifecycle.png)

각 데이터 처리 작업과 큐레이션 요청은 서로 다른 시점에 실행할 수 있다.

| 저장소 | 데이터 역할 | Ingestion Application | Curation Backend |
| --- | --- | --- | --- |
| Raw Data Store | 수집 시점의 원본 데이터 | 읽기 / 쓰기 | 접근하지 않음 |
| Coffee Database | 가공된 커피 정보의 기준 데이터 저장소(Source of Truth) | 읽기 / 쓰기 | 읽기 |
| Vector Database | 재생성 가능한 검색용 파생 데이터(Derived Data) | 읽기 / 쓰기 | 검색 / 읽기 |

Ingestion Application이 커피 데이터의 변경을 전담한다. Curation Backend는 커피 데이터를 읽기만 한다. **표의 접근 범위는 논리적인 책임을 나타낸다.**

Raw Data Store의 원본 데이터로 가공 데이터를 재생성하고, Coffee Database의 기준 데이터로 검색용 데이터를 재구축할 수 있도록 구성한다. **저장소 분리만으로 데이터 일관성과 실험 재현성이 보장되지는 않는다.**

### 7.2. Embedding

![Embedding Workflow](diagrams/embedding-workflow.png)

Ingestion Application은 검색 대상 텍스트의 임베딩을 생성하여 Vector Database에 등록한다. 의미 기반 검색 시 Curation Backend는 사용자 질의의 임베딩을 생성하여 저장된 벡터와의 유사도를 기준으로 검색한다.

검색 대상 텍스트와 사용자 질의의 임베딩은 서로 비교 가능한 벡터 공간에 속해야 한다. **임베딩 모델이나 관련 설정을 변경할 때는 인덱싱과 검색 설정을 함께 검토하고 호환성을 유지한다.**

## 8. Open Issues

| 항목 | 미해결 설계 문제 |
| --- | --- |
| 외부 시스템 | AI Model Service 제공 업체 및 연동 인터페이스 |
| 데이터 관리 | 저장소 간 동기화와 삭제 전파, 데이터베이스 접근 권한 |
| 검색 | 인덱싱과 질의에 공통으로 적용할 임베딩 모델과 검색 전략 |
| 품질 요구사항 | 검색 적합성, 응답 근거성, 추천 적합성의 평가 기준과 성능 요구사항 |
| Curation Backend | 사용자 요구 조건의 해석, 검색 경로, 추천 상품 선정 방식, 응답 생성 흐름 및 API 계약 |
| 배포 | 실행 환경과 운영 규모, 네트워크 구성, TLS 설정 |
