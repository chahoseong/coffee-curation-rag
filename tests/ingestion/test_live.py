"""Opt-in public sample. No real bodies are persisted, even on failure."""

import os
import socket
from pathlib import Path
from uuid import uuid4

import httpx2
import pytest

from coffee_curation.ingestion.access import Access, HostBudget
from coffee_curation.ingestion.pipeline import Request, execute
from coffee_curation.ingestion.registry import SOURCES
from coffee_curation.ingestion.repository import Repository, Snapshot


@pytest.mark.skipif(
    os.environ.get("COFFEE_LIVE") != "1",
    reason="set COFFEE_LIVE=1 for public HTTP samples",
)
@pytest.mark.parametrize(
    ("source", "roles"),
    [
        ("unspecialty/wolpick", {"catalog", "category"}),
        ("unspecialty/all-beans", {"listing", "product", "offer"}),
        ("bean-brothers/shop", {"listing", "product"}),
    ],
)
def test_public_replay(
    source: str, roles: set[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    spec = SOURCES[source]
    scope = Request([source], probe=True).scope(spec)
    root = Path("data/raw")
    if (root / source / "REVOKED").exists():
        pytest.skip("source suspended")
    writer = Repository(root).begin(source, probe=True)
    with httpx2.Client(
        timeout=httpx2.Timeout(30, connect=5),
        headers={"User-Agent": "CoffeeCurationResearch/0.1"},
    ) as client:
        access = Access(client, HostBudget(root), spec.allowed)
        m, interrupted = execute(access, writer, spec, scope, uuid4())
    assert not interrupted and m.status == "complete", m.issues
    assert roles <= {t.role for t in m.tasks if t.status == "succeeded"}

    def offline(*args: object) -> None:
        pytest.fail("network during replay")

    monkeypatch.setattr(socket, "socket", offline)
    for _ in range(2):
        replay = Snapshot(
            type(m).model_validate_json(m.model_dump_json()), None, writer.memory
        )
        replay.verify()
        assert all(replay.read(a.id) for a in m.artifacts)
