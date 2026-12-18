# Collecting Data

이 문서는 `coffee-ingestion` CLI로 외부 커피 데이터를 수집해 스냅샷으로 저장하고, 저장된 원본을 오프라인에서 검증·조회하는 방법을 안내합니다.

## 1. Prerequisites

- **필수**: Python 3.12, uv
- 전체 원두 수집과 빈브라더스의 `option-dom`에는 Chrome과 [Playwright](#35-using-optional-features)가 필요합니다.

PowerShell에서 프로젝트 루트로 이동해 의존성을 설치하세요.

```powershell
uv sync --locked
```

수집과 조회는 모두 현재 작업 디렉터리의 `data/raw/`를 사용합니다. 저장한 스냅샷을 다시 열 때도 프로젝트 루트에서 실행하세요.

## 2. Available Data Sources

먼저 등록된 데이터 소스와 지원 옵션을 확인하세요.

```powershell
uv run coffee-ingestion sources
```

등록된 소스마다 JSON 한 줄이 출력됩니다.

- **`source`**: 수집 명령의 `--source`에 전달하는 소스 키입니다.
- **`sampleable`**: `--limit`으로 상세 조회 수를 제한할 수 있는지 나타냅니다.
- **`features`**: `--with`로 선택할 수 있는 추가 기능 목록입니다.

| 소스 키 | 기본 수집 대상 | `--limit` | `--with` |
| --- | --- | --- | --- |
| `unspecialty/wolpick` | 월픽의 열린 가격표 카탈로그와 커피 분류별 상세 JSON | 미지원 | 없음 |
| `unspecialty/all-beans` | 페이지별 목록, 렌더링된 상세 HTML, 구매 정보, 본문 첨부 이미지 | 지원 | 없음 |
| `bean-brothers/shop` | 원두 카테고리 목록과 세트 등을 제외한 단품 상세 HTML | 지원 | `option-dom` |

`unspecialty/wolpick`과 `unspecialty/all-beans`에는 같은 상품이 포함될 수 있으므로 소스별 수집 건수를 더해 고유 상품 수로 사용하지 마세요. 상품 특성과 큐레이션 정보의 차이는 [데이터 소스 선정 근거](../../research/data-sources/source-selection.md#7-coverage-and-limitations)에서 확인할 수 있습니다.

## 3. Running Collection

**`--probe`는 원본 저장 여부를, `--limit`은 상세를 조회할 상품 수를 제어합니다.** 실행 전에 아래 사항을 확인하세요.

- `--probe`로 실행해도 **실제 외부 요청이 발생합니다.**
- 정기 수집이나 장기 보존을 계획한다면 [소스별 조사 결과](../../research/data-sources/source-selection.md#54-usage-restrictions)와 이용 조건을 먼저 확인하세요.
- 본문 검사는 일부 인증 정보 패턴만 탐지하므로 **저장 전에는 민감 정보가 포함될 가능성도 검토하세요.**

| 목적 | 옵션 | 웹 상품 상세 범위 | 스냅샷 저장 |
| --- | --- | --- | --- |
| 응답 확인 | `--probe` | 기본 1건. `--limit`으로 1~3건 지정 가능 | 안 함 |
| 표본 보존 | `--limit N` | 최대 N건 | 저장 |
| 소스 전체 보존 | 두 옵션 모두 생략 | 해당 소스에서 발견한 수집 대상 전체 | 저장 |

### 3.1. Previewing Data

원본을 디스크에 저장하지 않고 수집 동작만 먼저 확인하세요.

```powershell
uv run coffee-ingestion collect --probe --source bean-brothers/shop
```

- **확인할 출력**: `probe`가 `true`이고 `results`의 `snapshot_id`가 `null`이면 정상입니다.
- **동작 참고**: 목록을 탐색해 대상 상품 상세를 조회한 뒤 메모리에서 검증하고 폐기합니다. 디스크에는 동시 실행 방지와 요청 간격 제어에 필요한 파일만 남습니다.
- **월픽 예외**: `unspecialty/wolpick`은 한 파일에 여러 상품이 들어 있어 `--probe`로도 대상 분류 파일을 모두 요청하며 `--limit`은 사용할 수 없습니다.

### 3.2. Collecting a Sample

빈브라더스 목록과 목록 순서상 첫 번째 수집 대상 단품의 상세를 스냅샷으로 저장합니다.

```powershell
uv run coffee-ingestion collect --source bean-brothers/shop --limit 1
```

- **확인할 출력**: [스냅샷 재조회](#5-managing-snapshots)에 사용할 `results`의 `snapshot_id`를 확인하세요.
- **옵션 참고**: `--limit`에는 양의 정수를 지정하세요. 목록 탐색과 상품 수 대조는 제한을 적용하기 전에 수행하며, 추가 기능을 함께 쓰면 상품 하나에도 여러 요청이 발생할 수 있습니다.

### 3.3. Collecting All Data

특정 소스에서 발견한 수집 대상 전체를 저장합니다.

```powershell
uv run --extra browser coffee-ingestion collect --source unspecialty/all-beans
```

목록을 페이지 번호순으로 조회해 품절 상품까지 포함하고 같은 상품 번호는 한 번만 수집합니다. 브라우저에서 상품마다 상세와 구매 조건을 확인하므로 처음에는 [표본으로 검증](#35-using-optional-features)하세요.

본문에 직접 첨부된 이미지는 별도 원본으로 보존합니다. 자동으로 연결된 패키지 사진과 관련 상품 이미지는 제외합니다. 같은 첨부 주소를 여러 상품이 사용하면 이미지 작업의 `parents`에 해당 상품 번호를 모두 남깁니다.

### 3.4. Collecting from Multiple Sources

여러 소스를 한 번에 실행하려면 소스마다 `--source`를 반복하세요.

```powershell
uv run coffee-ingestion collect --probe --source unspecialty/wolpick --source bean-brothers/shop
```

- **전체 수집 전환**: 위 명령에서 `--probe`를 빼면 각 소스의 전체 범위를 순서대로 수집하고 소스별 스냅샷을 같은 `run_id`로 묶습니다.
- **옵션 제한**: **`--limit` 또는 `--with`를 사용하려면 소스별로 명령을 나누어 실행하세요.**

### 3.5. Using Optional Features

전체 원두는 기본 수집에 브라우저를 사용합니다. 빈브라더스는 옵션 가격을 추가로 확인할 때만 사용합니다.

1. 먼저 Playwright 의존성을 설치하세요.

```powershell
uv sync --locked --extra browser
```

2. 확인할 기능에 맞는 명령을 선택해 실행하세요.

```powershell
uv run --extra browser coffee-ingestion collect --probe --source unspecialty/all-beans
```

```powershell
uv run --extra browser coffee-ingestion collect --probe --source bean-brothers/shop --with option-dom
```

- 전체 원두의 기존 `--with webmcp` 옵션은 제거했습니다. 구매 가능 시 옵션별 결과 행을 저장하고, 판매가 중단된 상품은 화면의 품절 또는 판매 대기 문구를 보존합니다.
- **옵션 DOM** (`option-dom`): 용량과 분쇄도 조합별로 선택한 결과 행 또는 품절 옵션의 HTML 조각을 관찰합니다. 분쇄도 메뉴의 추가 금액과 선택 후 표시되는 최종 금액을 구분합니다.

실행 시 아래 사항에 주의하세요.

- **표본 저장과 전체 실행**: **같은 표본을 저장하려면 `--probe`를 `--limit 1`로 바꾸세요.** `--probe`만 빼면 전체 대상에 추가 기능을 실행합니다.
- **부분 완료 가능성**: 추가 기능만 실패해도 실행 결과는 `partial`이 될 수 있습니다.
- **부가 요청과 재고 한계**: 브라우저는 페이지의 부가 요청도 보냅니다. **부가 요청까지 간격을 보장해야 하는 환경에서는 브라우저 기능을 사용하지 마세요.** 표본에서 확인한 옵션이나 품절 표시로 모든 상품의 실제 재고 수량을 판단할 수 없습니다.

## 4. Understanding Collection Results

`collect` 출력의 `results` 배열을 소스별로 확인하세요. 아래 예시는 가상 목록 두 페이지에서 상품 세 개를 발견하고 단품 한 개의 상세만 저장한 경우이며, 일부 필드만 발췌했습니다.

```json
{
  "source": "bean-brothers/shop",
  "scope": {"mode": "sample", "limit": 1, "features": [], "range": "category-count"},
  "status": "complete",
  "discovery": {"closed": true, "basis": "category-count", "reported": 3, "observed": 3},
  "counts": {"succeeded": 3, "failed": 0, "excluded": 2, "interrupted": 0},
  "artifacts": 3,
  "verified": true
}
```

### 4.1. Collection Status

| `status` | 의미 | 다음에 확인할 값 |
| --- | --- | --- |
| `complete` | 탐색을 마치고 요청 범위의 필수 원본을 모두 확보함 | `scope.mode`, `scope.features` |
| `partial` | 시작 자료는 확보했으나 누락, 탐색 문제 또는 실패·중단 작업이 있음 | `issues`, `errors` |
| `failed` | 유효한 시작 자료를 얻지 못했거나 저장 등이 실패함 | `reason` 또는 `errors`, `snapshot_id` |
| `blocked` | 잠금이나 접근 철회로 수집을 시작하지 못함 | `reason` |

**수집 성공 여부는 `status`로 판단하세요.** `verified: true`는 확보한 원본이 무결성 검사를 통과했다는 뜻입니다. `partial`이나 `failed`도 스냅샷으로 확정될 수 있습니다.

`complete`여도 개별 상품의 데이터 품질은 가공할 때 확인해야 합니다. 예를 들어 월픽 수집기는 상세 파일별 건수를 대조하며, 상품 코드 중복이나 상품명 차이만으로 수집에 실패하지 않습니다.

### 4.2. Collection Scope and Counts

위 예시의 `complete`는 표본 한 건에 적용됩니다. 각 숫자는 다음과 같이 읽으세요.

- **탐색 대상**: `discovery.observed`는 제외 전 발견한 고유 판매 번호 3개이며, 카테고리 표시 총수인 `reported`와 일치합니다. 제공자가 총수를 제시하지 않는 소스에서는 `reported`가 `null`일 수 있습니다.
- **작업**: `counts` 합계는 5건입니다. 목록 2건과 상세 1건이 성공했고, 세트 1건과 표본 제한을 넘은 상품 1건은 제외했습니다.
- **원본**: `artifacts`는 목록과 상세 HTML을 합쳐 3건입니다. 추가 기능을 사용하면 같은 상품에 여러 원본이 연결될 수 있습니다.

### 4.3. Exit Codes

PowerShell에서는 명령 직후 `$LASTEXITCODE`로 종료 코드를 확인하세요.

| 코드 | `collect` 실행 결과 |
| --- | --- |
| `0` | 요청한 모든 소스가 완료됨 |
| `1` | 부분 완료, 실패, 차단 또는 저장 오류 발생 |
| `2` | 지원하지 않는 옵션 조합 등 인자 오류 |
| `130` | 사용자가 수집을 중단함 |

## 5. Managing Snapshots

실행 요약은 `data/raw/runs/<run_id>/result.json`에, 소스별 스냅샷은 `data/raw/<platform>/<source>/snapshots/<snapshot_id>/`에 저장됩니다. `manifest.json`과 `artifacts/`는 함께 보존하세요. [저장 구조](../../architecture/storage/raw-data-store.md#51-storage-layout)에 해당하는 `data/raw/`는 Git 추적에서 제외됩니다.

네트워크 없이 아래 조회·검증 작업을 실행하려면 의존성을 미리 설치한 뒤 `.venv\Scripts\coffee-ingestion.exe`와 `.venv\Scripts\python.exe`를 직접 사용하세요.

### 5.1. Selecting a Snapshot

가공할 원본을 고를 때는 소스 키를 지정하세요. 첫 번째 명령은 최신 정상본을 선택합니다. 같은 결과를 다시 사용하려면 출력된 ID를 두 번째 명령에 지정하세요.

```powershell
uv run coffee-ingestion select --source unspecialty/wolpick
$snapshotId = Read-Host "snapshot_id"
uv run coffee-ingestion select --source unspecialty/wolpick --snapshot $snapshotId
```

- 자동 선택은 종료 시각이 가장 늦은 전체 수집 완료본부터 무결성을 검증합니다. `skipped`에서 건너뛴 ID와 사유를 확인하세요. 사용할 수 있는 원본이 없으면 종료 코드 1을 반환합니다.
- ID를 지정하면 해당 소스의 지정한 원본만 검증합니다. 표본이나 불완전한 스냅샷을 조사할 때는 [직접 조회](#54-reading-raw-data)를 사용하세요.
- Python에서는 `Repository().select(source)`가 반환한 결과의 `snapshot`과 `skipped`를 사용합니다. 수집 시점의 기준은 `collector_version`으로 확인하세요. 전체 원두 1.0 완료본은 2.0부터 수집하는 동적 상세, 구매 정보와 이미지까지 보장하지 않습니다.

### 5.2. Listing Snapshots

확정된 스냅샷 목록을 조회해 읽을 스냅샷 ID를 찾으세요.

```powershell
uv run coffee-ingestion snapshots --source bean-brothers/shop
```

- `--source`를 생략하면 모든 소스의 확정된 스냅샷을 나열합니다.
- 출력의 `started_at`, `scope`, `status`를 보고 읽을 스냅샷을 고르세요. 앞서 저장한 표본은 `sample` 범위이고 `complete`인 항목에서 찾을 수 있습니다.

### 5.3. Verifying Snapshots

선택한 스냅샷의 무결성을 오프라인에서 검증하세요.

```powershell
$snapshotId = Read-Host "snapshot_id"
uv run coffee-ingestion verify --snapshot $snapshotId
```

- 입력 요청이 나타나면 `snapshot_id`의 UUID를 따옴표 없이 붙여 넣으세요.
- 검증에 성공하면 스냅샷 ID, 수집 상태와 `verified: true`가 출력됩니다. 원본이 누락되거나 손상되면 외부에서 다시 받지 않고 오류를 반환합니다.

### 5.4. Reading Raw Data

프로젝트 루트에서 `uv run python`을 실행한 뒤 아래 코드를 입력하고 같은 `snapshot_id`를 넣으면 성공한 작업별로 키와 원본 바이트 수를 확인할 수 있습니다.

```python
from uuid import UUID

from coffee_curation.ingestion.repository import Repository


def read_snapshot(snapshot_id: UUID) -> None:
    snapshot = Repository().open(snapshot_id, allow_sample=True)
    for task in snapshot.manifest.tasks:
        if task.status == "succeeded" and task.artifact_id:
            body = snapshot.read(task.artifact_id)
            print(task.key, len(body))


read_snapshot(UUID(input("snapshot_id: ").strip()))
```

용도에 따라 `open()`의 조회 옵션을 선택하세요.

- **기본 `open(snapshot_id)`**: `source` 범위의 완료본만 엽니다.
- **`allow_sample=True`**: 위 예제처럼 완료된 표본까지 허용합니다.
- **`diagnostic=True`**: 부분 완료·실패 결과를 조사할 때 사용합니다.

[조회 조건](../../architecture/storage/raw-data-store.md#63-snapshot-retrieval)에 관계없이 무결성 검사는 항상 수행합니다.

## 6. Troubleshooting

| 증상 | 확인 및 대응 |
| --- | --- |
| `partial`이거나 상세가 누락됨 | `issues`와 `errors`에서 목록 건수 불일치, 잘못된 상세, 원두 카드·구매 옵션·첨부 이미지 실패 등을 구분하세요. 원인을 해결한 뒤 새 스냅샷으로 재수집하세요. |
| `blocked`가 표시됨 | `source-busy`이면 다른 실행이 끝날 때까지 기다리세요. `source-revoked`이면 소스 디렉터리의 `REVOKED` 표시와 접근 중단 사유를 확인하세요. |
| 호스트 요청이 중지됨 | 인증 요구나 반복된 요청 제한이 있었는지 확인하세요. 서버가 지정한 대기 시간과 접근 조건을 확인한 뒤 재시도하세요. |
| 브라우저 작업이 실패함 | Chrome 설치와 `--extra browser` 옵션을 확인하세요. 전체 원두는 상세 카드와 판매 상태를, 빈브라더스는 용량 선택 후 분쇄도 메뉴와 결과 행을 확인하세요. |
| `snapshot_id`가 없거나 목록이 비어 있음 | `--probe` 사용 여부, 작업 디렉터리, 저장 오류와 쓰기 권한을 확인하세요. |
| 목록에 있는 스냅샷을 열 수 없음 | `verify` 후 표본·진단 조회 조건을 확인하세요. 기존 보존 기한(`retain_until`)이 지났거나 `REVOKED`가 있으면 진단 모드에서도 본문을 읽을 수 없으며, 파일은 자동 삭제되지 않습니다. |
| 무결성 검증에 실패함 | Manifest와 원본 파일의 누락·변경 여부를 확인하세요. 보존본을 복구하거나 새로 수집하세요. |
| 중단 후 `stale_staging`이 표시됨 | 이전 실행이 끝났는지 확인하고 임시 자료를 검토하세요. **미확정 디렉터리를 수동으로 이동하지 마세요.** 재실행하면 새 스냅샷이 생성됩니다. |

---

새 데이터 소스를 추가하는 방법은 [Adding Data Sources](adding-data-sources.md)를 참고하세요.
