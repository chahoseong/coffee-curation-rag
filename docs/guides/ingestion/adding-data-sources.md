# Adding Data Sources

## 1. Overview

같은 플랫폼의 데이터라도 **독립적으로 선택해 별도 스냅샷에 보존**하려면 새 소스로 등록한다. 기존 소스와 함께 수집해 한 스냅샷에 담으려면 [기존 수집기 확장](#5-reusing-and-extending-existing-components)부터 확인한다.

| 작업 | 변경할 곳 |
| --- | --- |
| 새 플랫폼의 첫 소스 추가 | `collectors/<platform>/` 패키지와 소스 모듈을 만들고 `registry.py`에 등록 |
| 기존 플랫폼에 독립적인 소스 추가 | 기존 패키지에 소스 모듈을 만들고 `registry.py`에 등록 |
| 기존 소스에 선택 기능 추가 | 해당 모듈의 조회 로직과 `SOURCE` 선언 |
| 새로운 접근 기술 도입 | `access/`의 접근 모듈과 이를 호출할 수집기 |

- **기준 경로**: 아래 소스 경로는 [`src/coffee_curation/ingestion/`](../../../src/coffee_curation/ingestion/)을 기준으로 한다.
- **개발 환경**: [개발 가이드](../development.md#2-setting-up-the-development-environment)에 따라 환경을 준비한다.
- **실행 위치**: 모든 명령은 프로젝트 루트에서 실행한다.

## 2. Creating a Source Module

1. 등록할 고유 키를 `platform/source` 형식으로 정한다. 키에는 영문 소문자, 숫자와 하이픈(`-`)을 사용하고, Python 패키지와 모듈 이름에는 하이픈 대신 밑줄(`_`)을 쓴다. 예를 들어 `unspecialty/all-beans`는 [`unspecialty/all_beans.py`](../../../src/coffee_curation/ingestion/collectors/unspecialty/all_beans.py)에 대응한다.
2. [`collectors/`](../../../src/coffee_curation/ingestion/collectors/)에서 플랫폼 패키지를 찾는다. 새 플랫폼이면 디렉터리와 `__init__.py`를 만든다.
3. 플랫폼 패키지에 `<source>.py`를 만든다. 이 모듈에 허용 주소 판별 함수 `allowed`, 수집 함수 `collect`와 소스 선언 `SOURCE`를 둔다.

```text
collectors/
└── <platform>/
    ├── __init__.py
    └── <source>.py
```

## 3. Implementing a Collector

`collect(access, scope)`에서 대상 발견, 요청 순서, 응답 검증을 구현하고 이벤트를 반환한다. 작업 집계, 최종 상태 판정, 원본 저장은 [Collection Pipeline](../../../src/coffee_curation/ingestion/pipeline.py)과 Repository가 처리한다.

### 3.1. Accessing External Data

- **허용 주소 (`allowed`)**: 시작 주소와 수집 중 발견할 후속 주소를 모두 허용하도록 판별한다.
- **HTTP 요청 (`access.get(url)`)**: HTTP GET에는 전달받은 [`access.get(url)`](../../../src/coffee_curation/ingestion/access/http.py)을 사용한다(허용 주소·HTTPS 검사, 호스트별 요청 간격, 일시적 오류 재시도 자동 적용).
- **범위와 기능 적용 (`scope`)**: 직접 순회한다면 `scope.limit`에 맞춰 대상을 제한하고 `scope.features`에 지정된 기능만 수행한다(Pipeline은 지원 여부만 검증한다).
- **공통 위임 (`web_collect`)**: [`web_collect`](#51-listing-collection)를 사용하면 `access`와 `scope`를 그대로 넘겨 두 작업을 위임할 수 있다.

### 3.2. Reporting Collection Events

[월픽 수집기](../../../src/coffee_curation/ingestion/collectors/unspecialty/wolpick.py)처럼 직접 순회한다면 `collect`에서 다음 순서로 [이벤트](../../../src/coffee_curation/ingestion/models.py)를 `yield`한다.

1. **원본을 요청하기 전에** `Discovered`로 작업을 등록한다. 작업 키는 스냅샷 안에서 고유해야 한다. 후속 작업은 먼저 등록한 부모의 키를 참조한다.
2. **등록한 작업마다 한 번씩** 같은 키로 결과를 보고한다. 부모 작업의 결과를 자식보다 먼저 보고한다.
   - 보존할 원본이 있으면 `Captured`로 전달한다. 검증에 실패한 원본을 진단용으로 남길 때는 `problem`에 실패 사유를 함께 전달한다.
   - 원본을 얻지 못하면 `Failed`로 보고한다. `AccessError`를 처리할 때는 오류 코드와 시도 이력을 함께 넘긴다.
   - 표본 제한 등으로 의도적으로 제외한 대상은 `Excluded`로 보고한다.
3. **모든 작업을 처리한 뒤** `Finished`를 한 번만 보낸다. `Discovery`에 탐색 범위와 관찰 수를 기록하고, 누락 등으로 탐색이 불완전하면 `closed=False`로 설정하고 사유를 함께 전달한다.

아래는 단일 문서를 수집하는 최소 이벤트 보고 예시다.

```python
def collect(access: Access, scope: Scope) -> Iterator[Event]:
    yield Discovered("catalog", "catalog", "current")
    try:
        payload = access.get(URL)
    except AccessError as exc:
        yield Failed("catalog", exc.code, exc.attempts)
        return
    yield Captured("catalog", payload, problem=validate(payload.body))
    yield Finished(Discovery(closed=True, basis=scope.range, observed=1))
```

- **개별 실패 처리**: 예외를 밖으로 던지지 않고 이벤트로 보고한다. **처리하지 않은 예외가 수집기 밖으로 나가면** Pipeline은 해당 소스의 수집을 중단하고 미결 작업을 `interrupted`로 기록한다.
- **`Finished` 누락**: **`Finished`를 보내지 않으면** [탐색 미완료](../../architecture/ingestion/data-collection.md#63-collection-completeness)로 처리한다.

## 4. Declaring and Registering a Source

1. 소스 모듈에서 [`Source`](../../../src/coffee_curation/ingestion/contracts.py)에 `collect`와 `allowed`를 연결하고 `extent`로 탐색 범위를 지정해 `SOURCE`를 선언한다. 상품 단위로 제한할 수 없다면 `sampleable=False`로 설정하고, 선택 기능은 수집기가 처리할 이름만 `features`에 넣는다.

```python
SOURCE = Source(
    collect=collect,
    allowed=allowed,
    extent="one-document",
    features=(),
    sampleable=False,
)
```

2. [`registry.py`](../../../src/coffee_curation/ingestion/registry.py)에서 모듈을 가져오고 `SOURCES`에 소스 키와 `모듈명.SOURCE`를 연결한다.

```python
SOURCES = {
    ...,
    "<platform>/<source>": <source>.SOURCE,
}
```

3. 아래 명령으로 새 키의 `range`(`extent` 값), `sampleable`, `features`가 선언과 일치하는지 확인한다. 이 명령은 외부 요청을 보내지 않는다.

```powershell
uv run coffee-ingestion sources
```

기존 수집 계약과 원본 형식을 유지하면 CLI, Pipeline, Repository에 소스별 분기를 추가하지 않는다. CLI와 Pipeline이 `registry.py`를 함께 읽기 때문이다.

## 5. Reusing and Extending Existing Components

### 5.1. Listing Collection

상세 주소를 고정 접두사와 상품 번호로 만들 수 있다면 [`web_collect`](../../../src/coffee_curation/ingestion/collectors/listing.py)에 목록 해석 함수와 상세 검증 함수를 연결한다. 목록 순회, 중복 제거, 표본 제한과 이벤트 보고를 위임할 수 있으며, 탐색 순서가 다르면 [직접 이벤트를 보고한다](#32-reporting-collection-events).

### 5.2. Optional Features

1. [전체 원두 수집기](../../../src/coffee_curation/ingestion/collectors/unspecialty/all_beans.py)처럼 기능 이름과 조회 함수를 한곳에 정의한다.
2. `web_collect`의 `observations`와 `Source`의 `features`에 같은 기능 이름을 등록한다.
3. 조회 함수는 첫 결과를 전달받은 키로 보고한다(`web_collect`가 상품별 각 선택 기능의 첫 작업을 미리 등록한다). [빈브라더스 수집기](../../../src/coffee_curation/ingestion/collectors/bean_brothers/shop.py)처럼 원본이 여러 건이면 두 번째부터 새 작업을 등록한다.

아래는 `OBSERVATIONS`로 `web_collect`와 `Source`의 기능 이름을 함께 관리하는 패턴이다([전체 원두 수집기](../../../src/coffee_curation/ingestion/collectors/unspecialty/all_beans.py) 기준).

```python
OBSERVATIONS: dict[str, Observation] = {"webmcp": webmcp}

def collect(access: Access, scope: Scope) -> Iterator[Event]:
    return web_collect(
        access, scope,
        start=START_URL, parse=parse_page, prefix=DETAIL_PREFIX,
        valid_detail=valid_detail, observations=OBSERVATIONS,
    )

SOURCE = Source(collect, allowed, "listing-links", tuple(OBSERVATIONS))
```

### 5.3. Access Methods

- **기존 기능 재사용**: 브라우저 세션은 [`open_page`](../../../src/coffee_curation/ingestion/access/browser.py), WebMCP 호출은 [`invoke`](../../../src/coffee_curation/ingestion/access/webmcp.py)를 사용한다.
- **새 모듈 추가**: 새 기술이 필요하면 `access/`에 모듈을 추가하고 명시적인 외부 요청을 `with access.slot(url):` 안에서 실행한다.
- **선택 의존성**: 호출 시점에 불러온다.
- **결과 반환 (`Payload`)**: 원본 바이트와 출처를 `Payload`에 담아 수집기에 반환한다. 기존 형식으로 표현할 수 없는 원본은 [저장 형식의 호환성](../../architecture/storage/raw-data-store.md#74-versioning-and-compatibility)을 검토한다.

## 6. Testing the Integration

### 6.1. Local Mock Tests

- **가상 응답 실행**: [`tests/ingestion/test_collection.py`](../../../tests/ingestion/test_collection.py)의 `batch`를 참고해 가상 응답과 임시 저장소로 등록한 소스를 실행한다.
- **Manifest 확인**: 요청한 범위와 작업 결과가 Manifest에 반영됐는지 확인한다. 선택 기능을 추가했다면 해당 기능이 실패해도 기본 원본과 실패 사유가 남는지 확인한다.
- **오프라인 재조회**: `test_shared_file_immutable_offline`처럼 외부 접속을 차단하고 저장소를 다시 열어 같은 스냅샷을 두 번 읽고 매번 원본 바이트가 입력과 일치하는지 확인한다.
- **실행 방법**: [개발 가이드](../development.md#41-running-tests)를 참고한다.

### 6.2. Live Probe Check

외부 접근이 가능할 때 등록한 키로 [수집 결과](collecting-data.md#4-understanding-collection-results)를 확인한다.

```powershell
$sourceKey = Read-Host "platform/source"
uv run coffee-ingestion collect --probe --source $sourceKey
```

- **`--probe` 동작**: 실제 요청을 보내고 원본을 메모리에만 둔다.
- **요청 범위**: 기본값은 상품 한 건이며, **표본을 지원하지 않는 소스는 전체 범위를 요청한다.**

### 6.3. Live HTTP Tests

1. 새 소스에도 실제 HTTP 연동 검증이 필요하면 [`test_live.py`](../../../tests/ingestion/test_live.py) 매개변수에 소스 키와 성공해야 하는 작업 역할을 직접 추가한다(등록부와 별도로 관리한다).
2. 아래 명령으로 테스트를 실행한다. **이 명령은 해당 파일에 지정한 모든 소스에 요청을 보낸다.**

```powershell
$previousLive = $env:COFFEE_LIVE
try {
    $env:COFFEE_LIVE = "1"
    uv run --extra browser pytest tests/ingestion/test_live.py -q
} finally {
    $env:COFFEE_LIVE = $previousLive
}
```

- **검증 범위**: HTTP 테스트는 외부 접속을 차단한 뒤 메모리에서 Manifest와 원본을 다시 읽는다. 디스크 저장과 재조회는 로컬 테스트에서 검증한다.
- **브라우저 선택 기능**: [WebMCP와 옵션 DOM](collecting-data.md#35-using-optional-features)은 HTTP 테스트와 별도로 단품 한 건부터 확인한다.
