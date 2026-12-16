from pathlib import Path

from coffee_curation.ingestion.repositories.raw_data import (
    RawDataRepository,
    Snapshot,
)
from coffee_curation.ingestion.unspecialty.collectors.api import (
    UnspecialtyApiCollector,
)


def collect_unspecialty_monthly_pick() -> Snapshot:
    collector = UnspecialtyApiCollector()

    repository = RawDataRepository(
        root=Path("data/raw/unspecialty/monthly-pick"),
    )

    with repository.create_snapshot() as snapshot:
        for data in collector.collect():
            snapshot.save(
                path=data.path,
                content=data.content,
                metadata={
                    "source_url": data.source_url,
                    "collected_at": data.collected_at.isoformat(),
                },
            )

    return snapshot
