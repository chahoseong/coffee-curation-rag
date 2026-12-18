# Development

## 1. Prerequisites

- **필수**: Python 3.12, uv
- **선택**: Chrome([브라우저로 상품 옵션을 확인할 때](ingestion/collecting-data.md#35-using-optional-features)만 필요)
- **실행 위치**: 모든 명령은 프로젝트 루트의 PowerShell에서 실행한다.

## 2. Setting Up the Development Environment

```powershell
uv sync --locked --extra browser
```

- [`uv.lock`](../../uv.lock)에 고정된 버전으로 프로젝트와 개발 도구를 `.venv`에 설치한다.
- `--extra browser`는 브라우저 수집 코드의 타입 검사에 필요한 Playwright를 포함한다.
- 이후 명령은 `uv run`으로 실행하므로 **가상환경을 별도로 활성화할 필요가 없다.**

## 3. Code Quality

Ruff로 코드 규칙과 서식을 확인하고 mypy로 타입을 검사한다. 다음 명령은 소스 파일을 수정하지 않는다.

```powershell
uv run --extra browser ruff check
uv run --extra browser ruff format --check
uv run --extra browser mypy .
```

검사 대상과 규칙은 [`pyproject.toml`](../../pyproject.toml)에서 관리한다.

## 4. Testing

### 4.1. Running Tests

기본 수집 테스트는 가상 응답과 임시 저장소를 사용한다. **외부 요청 없이 실행하려면 현재 셸에서 `COFFEE_LIVE`가 `1`로 설정되어 있지 않은지 확인한다.**

```powershell
uv run --extra browser pytest -q
```

기본 실행에서 실제 HTTP 테스트는 `skipped`로 표시된다. 건너뛴 이유는 `pytest`에 `-rs` 옵션을 추가해 확인한다.

### 4.2. Running Integration Tests

`COFFEE_LIVE=1`을 설정하면 전체 테스트 실행에도 외부 플랫폼에 요청을 보내는 테스트가 포함된다. 필요한 경우 [데이터 수집 연동 테스트](ingestion/adding-data-sources.md#63-live-integration-tests) 절차에 따라 해당 테스트만 실행하고 환경 변수를 원래 값으로 복원한다.
