# Coffee Curation RAG

국내 커피 큐레이션 플랫폼의 상품 정보와 큐레이션 설명을 바탕으로 취향과 예산에 맞는 원두를 추천하는 검색 증강 생성(RAG) 시스템을 개발합니다.

## Features

- **데이터 수집**: Unspecialty 월픽 API, 전체 원두 목록과 빈브라더스 판매 페이지에서 상품 정보와 큐레이션 설명을 수집합니다.
- **원본 재사용**: 수집한 원본을 소스별 스냅샷으로 보존하고, 외부 접속 없이 무결성을 검증하거나 다시 읽을 수 있습니다.
- **검색 및 추천** *(설계 단계)*: 커피 지식 검색과 질의응답, 사용자 취향에 맞는 상품 비교 및 추천을 목표로 합니다.

## Tech Stack

| Category | Technologies |
| --- | --- |
| Language | Python |
| Data Collection | HTTPX2, Beautiful Soup, Playwright |
| Data Validation | Pydantic |

## Documentation

- **Research**
  - [플랫폼 비교와 데이터 소스 선정 근거](docs/research/data-sources/source-selection.md)
- **Architecture**
  - [시스템 전체 구조](docs/architecture/overview.md)
  - [데이터 수집·가공·인덱싱 설계](docs/architecture/ingestion/overview.md)
- **Guides**
  - [데이터 수집과 원본 조회](docs/guides/ingestion/collecting-data.md)
  - [데이터 소스 추가](docs/guides/ingestion/adding-data-sources.md)
  - [개발 환경과 테스트](docs/guides/development.md)
