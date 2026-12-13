workspace "Coffee Curation System" "커피 큐레이션 시스템의 아키텍처 설계 모델" {
    model {
        consumer = person "Coffee Consumer" "커피 정보를 얻고 자신에게 적합한 커피를 선택한다."
        admin = person "Data Administrator" "큐레이션에 사용되는 커피 데이터를 관리한다."

        curation = softwareSystem "Coffee Curation System" "커피 관련 지식과 상품 정보를 활용하여 사용자가 자신의 취향과 요구에 적합한 커피를 선택하도록 지원한다." {
            cli = container "CLI Client" "사용자의 큐레이션 요청을 전달하고 응답을 표시한다." "Python" {
                tags "CLI"
            }
            backend = container "Curation Backend" "커피 데이터를 검색하고 단일 질의에 대한 응답을 생성한다." "Python, FastAPI"
            ingestion = container "Ingestion Application" "외부 커피 데이터를 수집, 가공, 저장 및 인덱싱한다." "Python" {
                tags "CLI"
                ingestionCli = component "CLI" "명령어를 해석하고 Pipeline을 실행하며 작업 결과를 표시한다." "Python, argparse" {
                    tags "CLI"
                }
                collectionPipeline = component "Collection Pipeline" "데이터 수집 및 원본 저장 작업의 실행을 제어한다." "Python"
                transformationPipeline = component "Transformation Pipeline" "데이터 추출, 표준화 및 저장 작업의 실행을 제어한다." "Python"
                indexingPipeline = component "Indexing Pipeline" "검색용 데이터 구성, 임베딩 생성 및 등록 작업의 실행을 제어한다." "Python"
                dataCollection = component "Data Collection" "외부 데이터 출처에서 원본 커피 데이터를 수집한다." "Python, HTTPX2"
                dataExtraction = component "Data Extraction" "출처별 원본 데이터에서 필요한 커피 정보를 추출한다." "Python"
                dataStandardization = component "Data Standardization" "추출한 커피 정보를 시스템 내부 데이터 모델에 맞게 정규화하고 검증한다." "Python, Pydantic"
                indexPreparation = component "Index Preparation" "가공된 커피 데이터를 검색 대상 텍스트와 메타데이터로 구성한다." "Python"
                embeddingGenerator = component "Embedding Generator" "외부 모델 서비스를 이용하여 검색 대상 텍스트의 임베딩 벡터를 생성한다." "Python, Model Provider SDK (TBD)"
                rawDataRepository = component "Raw Data Repository" "원본 데이터와 수집 메타데이터를 저장하고 조회한다." "Python, File I/O"
                coffeeDataRepository = component "Coffee Data Repository" "가공된 커피 상품 및 지식 데이터를 저장, 갱신 및 조회한다." "Python, SQLAlchemy ORM, Psycopg 3"
                vectorRepository = component "Vector Repository" "검색용 데이터를 등록, 조회, 갱신 및 삭제한다." "Python, Weaviate Python Client v4"
            }
            raw = container "Raw Data Store" "수집한 원본 데이터를 보존하고 재처리에 필요한 데이터를 제공한다." "Local File System" {
                tags "File Store"
            }
            coffeeDb = container "Coffee Database" "가공된 커피 상품 및 지식 데이터를 관리한다." "PostgreSQL" {
                tags "Database"
            }
            vectorDb = container "Vector Database" "임베딩 벡터와 검색용 데이터 및 인덱스를 관리하고 검색 기능을 제공한다." "Weaviate" {
                tags "Database"
            }
        }

        // 여러 독립적인 외부 데이터 제공 시스템을 개념적으로 묶은 요소.
        sources = softwareSystem "Coffee Data Sources" "커피 관련 지식과 상품 정보를 제공한다." {
            tags "External,Grouped"
        }
        ai = softwareSystem "AI Model Service" "텍스트 생성 및 임베딩 기능을 제공한다." {
            tags "External,TBD"
        }

        consumer -> curation "커피 정보를 조회하고 상품 추천을 요청한다."
        admin -> curation "커피 데이터 수집 및 관리를 수행한다."
        curation -> sources "커피 관련 지식과 상품 정보를 수집한다."
        curation -> ai "텍스트 생성 및 임베딩을 요청한다."

        consumer -> cli "커피 정보 및 추천을 요청한다." "CLI"
        admin -> ingestion "데이터 수집 및 관리 작업을 실행한다." "CLI"
        cli -> backend "큐레이션을 요청한다." "HTTP(S) / JSON"
        ingestion -> sources "커피 정보를 수집한다." "HTTP(S)"
        ingestion -> raw "원본 데이터를 저장하고 읽는다." "File I/O"
        ingestion -> coffeeDb "가공된 데이터를 저장하고 읽는다." "PostgreSQL Protocol"
        ingestion -> vectorDb "검색용 데이터와 인덱스를 관리한다." "gRPC / HTTP"
        ingestion -> ai "임베딩 생성을 요청한다." "HTTPS"
        backend -> coffeeDb "커피 상품 및 지식 데이터를 조회한다." "PostgreSQL Protocol"
        backend -> vectorDb "검색용 데이터를 검색한다." "gRPC / HTTP"
        backend -> ai "질의 임베딩 및 응답 생성을 요청한다." "HTTPS"

        // Ingestion Application — Component relationships
        admin -> ingestionCli "데이터 관리 명령을 실행한다." "CLI"
        ingestionCli -> collectionPipeline "데이터 수집 작업을 실행한다." "Python function call"
        ingestionCli -> transformationPipeline "데이터 가공 작업을 실행한다." "Python function call"
        ingestionCli -> indexingPipeline "인덱싱 작업을 실행한다." "Python function call"

        collectionPipeline -> dataCollection "원본 데이터 수집을 요청한다." "Python function call"
        collectionPipeline -> rawDataRepository "수집한 원본 데이터를 저장한다." "Python function call"
        dataCollection -> sources "외부 커피 데이터를 수집한다." "HTTP(S)"

        transformationPipeline -> rawDataRepository "가공할 원본 데이터를 조회한다." "Python function call"
        transformationPipeline -> dataExtraction "커피 정보 추출을 요청한다." "Python function call"
        transformationPipeline -> dataStandardization "데이터 정규화 및 검증을 요청한다." "Python function call"
        transformationPipeline -> coffeeDataRepository "가공된 데이터를 저장한다." "Python function call"

        indexingPipeline -> coffeeDataRepository "가공된 커피 데이터를 조회한다." "Python function call"
        indexingPipeline -> indexPreparation "검색용 데이터 구성을 요청한다." "Python function call"
        indexingPipeline -> embeddingGenerator "임베딩 생성을 요청한다." "Python function call"
        indexingPipeline -> vectorRepository "검색용 데이터를 등록하고 관리한다." "Python function call"
        embeddingGenerator -> ai "임베딩 생성을 요청한다." "HTTPS"

        rawDataRepository -> raw "원본 데이터를 저장하고 조회한다." "File I/O"
        coffeeDataRepository -> coffeeDb "가공된 데이터를 저장하고 조회한다." "PostgreSQL Protocol"
        vectorRepository -> vectorDb "검색용 데이터를 관리한다." "gRPC / HTTP"
    }

    views {
        systemContext curation "SystemContext" {
            include *
            autoLayout tb
        }

        container curation "Containers" {
            include *
            autoLayout tb
        }

        component ingestion "IngestionComponents" {
            include *
            autoLayout tb
        }

        dynamic ingestion "DataCollectionRuntime" {
            title "Data Collection"
            admin -> ingestionCli "데이터 수집 명령 실행"
            ingestionCli -> collectionPipeline "수집 작업 실행"
            collectionPipeline -> dataCollection "원본 데이터 수집 요청"
            dataCollection -> sources "외부 API 또는 웹사이트에서 원본 데이터 조회"
            collectionPipeline -> rawDataRepository "원본 데이터와 수집 메타데이터 저장 요청"
            rawDataRepository -> raw "원본 데이터와 수집 메타데이터 저장"
            autoLayout lr
        }

        dynamic ingestion "DataTransformationRuntime" {
            title "Data Transformation"
            admin -> ingestionCli "데이터 가공 명령 실행"
            ingestionCli -> transformationPipeline "가공 작업 실행"
            transformationPipeline -> rawDataRepository "가공할 원본 데이터 조회 요청"
            rawDataRepository -> raw "원본 데이터 읽기"
            transformationPipeline -> dataExtraction "원본 데이터에서 커피 정보 추출 요청"
            transformationPipeline -> dataStandardization "추출한 데이터의 정규화 및 검증 요청"
            transformationPipeline -> coffeeDataRepository "가공된 커피 데이터 저장 요청"
            coffeeDataRepository -> coffeeDb "가공된 커피 데이터 저장"
            autoLayout lr
        }

        dynamic ingestion "DataIndexingRuntime" {
            title "Data Indexing"
            admin -> ingestionCli "인덱싱 명령 실행"
            ingestionCli -> indexingPipeline "인덱싱 작업 실행"
            indexingPipeline -> coffeeDataRepository "기준 데이터 조회 요청"
            coffeeDataRepository -> coffeeDb "기준 데이터 조회"
            indexingPipeline -> indexPreparation "검색 대상 텍스트와 메타데이터 구성 요청"
            indexingPipeline -> embeddingGenerator "검색 대상 텍스트의 임베딩 생성 요청"
            embeddingGenerator -> ai "텍스트 임베딩 생성 요청"
            indexingPipeline -> vectorRepository "검색용 텍스트, 메타데이터 및 벡터 등록 요청"
            vectorRepository -> vectorDb "검색용 데이터 등록"
            autoLayout lr
        }

        dynamic curation "DataLifecycle" {
            title "Data Lifecycle"
            description "데이터 수집, 가공, 인덱싱과 검색에 걸친 대표 시나리오. 각 작업은 서로 다른 시점에 실행할 수 있다."
            ingestion -> sources "원본 데이터 수집"
            ingestion -> raw "원본 데이터 저장"
            ingestion -> raw "가공할 원본 데이터 조회"
            ingestion -> coffeeDb "가공 데이터 저장"
            ingestion -> coffeeDb "인덱싱 대상 데이터 조회"
            ingestion -> ai "임베딩 생성 요청"
            ingestion -> vectorDb "검색용 데이터 등록"
            backend -> vectorDb "검색용 데이터 검색"
            autoLayout lr
        }

        dynamic curation "EmbeddingWorkflow" {
            title "Embedding Workflow"
            description "인덱싱과 의미 기반 검색에서 사용하는 임베딩의 생성 및 활용. 인덱싱과 검색은 별도의 작업이다."
            ingestion -> coffeeDb "인덱싱 대상 데이터 조회"
            ingestion -> ai "검색 대상 텍스트의 임베딩 생성 요청"
            ingestion -> vectorDb "검색 대상 텍스트의 벡터 등록"
            backend -> ai "질의 임베딩 생성 요청"
            backend -> vectorDb "질의 벡터를 이용한 유사도 검색"
            autoLayout lr
        }

        styles {
            element "Person" {
                shape Person
                background #08427b
                color #ffffff
            }
            element "Software System" {
                shape RoundedBox
                background #1168bd
                color #ffffff
            }
            element "Container" {
                shape RoundedBox
                background #438dd5
                color #ffffff
            }
            element "Component" {
                shape RoundedBox
                background #85bbf0
                color #000000
            }
            element "Database" {
                shape Cylinder
            }
            element "File Store" {
                shape Folder
            }
            element "CLI" {
                shape Terminal
            }
            element "External" {
                background #707070
                color #ffffff
            }
        }
    }
}
