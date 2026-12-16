import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from coffee_curation.ingestion.repositories.raw_data import RawDataRepository


def test_snapshot_round_trip_and_read_only_access(tmp_path: Path) -> None:
    root = tmp_path / "raw" / "example"
    repository = RawDataRepository(root)
    content = b"\x00\xff\r\n\x80"
    labels = ["원본", "sample"]
    metadata: dict[str, object] = {
        "labels": labels,
        "properties": {"version": 1, "available": True, "note": None},
    }
    before = datetime.now(UTC)
    with repository.create_snapshot() as snapshot:
        assert snapshot.id.version == 4
        assert snapshot.created_at.tzinfo == UTC
        assert before <= snapshot.created_at <= datetime.now(UTC)
        snapshot.save("images/원본.bin", content, metadata)
        snapshot.save("index.html", b"<p>hello</p>", {})
        labels.clear()

    expected = {**metadata, "labels": ["원본", "sample"]}
    directory = root / str(snapshot.id)
    assert (directory / "data/images/원본.bin").read_bytes() == content
    assert json.loads((directory / "manifest.json").read_text(encoding="utf-8")) == {
        "id": str(snapshot.id),
        "created_at": snapshot.created_at.isoformat(),
        "files": {"images/원본.bin": expected, "index.html": {}},
    }
    restored = RawDataRepository(root).get_snapshot(snapshot.id)
    assert restored.id == snapshot.id
    assert restored.created_at == snapshot.created_at
    assert set(restored.list_paths()) == {"images/원본.bin", "index.html"}
    assert restored.read("index.html") == (b"<p>hello</p>", {})
    for completed in (snapshot, restored):
        assert completed.read("images/원본.bin") == (content, expected)
        with pytest.raises(RuntimeError):
            completed.save("another.bin", b"", {})
    with pytest.raises(FileNotFoundError):
        restored.read("missing.bin")


def test_only_completed_snapshots_are_visible_in_creation_order(tmp_path: Path) -> None:
    repository = RawDataRepository(tmp_path)
    assert repository.list_snapshots() == []
    assert repository.get_latest_snapshot() is None

    with repository.create_snapshot() as first:
        first.save("item", b"first", {})
        with pytest.raises(FileNotFoundError):
            repository.get_snapshot(first.id)
        assert repository.get_latest_snapshot() is None

        with repository.create_snapshot() as second:
            second.save("item", b"second", {})
        assert [s.id for s in repository.list_snapshots()] == [second.id]
        latest = repository.get_latest_snapshot()
        assert latest is not None and latest.id == second.id

    expected = sorted([first, second], key=lambda s: (s.created_at, s.id), reverse=True)
    assert [s.id for s in repository.list_snapshots()] == [s.id for s in expected]
    latest = repository.get_latest_snapshot()
    assert latest is not None and latest.id == expected[0].id
    assert repository.get_snapshot(first.id).read("item") == (b"first", {})
    assert repository.get_snapshot(second.id).read("item") == (b"second", {})


def test_collection_failure_removes_only_the_unfinished_snapshot(
    tmp_path: Path,
) -> None:
    repository = RawDataRepository(tmp_path)
    with repository.create_snapshot() as previous:
        previous.save("item", b"previous", {})

    with pytest.raises(RuntimeError, match="collection failed"):
        with repository.create_snapshot() as failed:
            failed.save("item", b"partial", {})
            raise RuntimeError("collection failed")

    assert not (tmp_path / ".staging" / str(failed.id)).exists()
    assert not (tmp_path / str(failed.id)).exists()
    assert [s.id for s in repository.list_snapshots()] == [previous.id]
    assert repository.get_snapshot(previous.id).read("item") == (b"previous", {})


def test_manifest_serialization_failure_leaves_no_snapshot(tmp_path: Path) -> None:
    repository = RawDataRepository(tmp_path)
    with pytest.raises(TypeError):
        with repository.create_snapshot() as snapshot:
            snapshot.save("item", b"raw", {"not_json": object()})
    assert not (tmp_path / ".staging" / str(snapshot.id)).exists()
    assert not (tmp_path / str(snapshot.id)).exists()
    assert repository.list_snapshots() == []


def test_duplicate_save_cannot_overwrite_a_file(tmp_path: Path) -> None:
    repository = RawDataRepository(tmp_path)
    with repository.create_snapshot() as snapshot:
        snapshot.save("file", b"original", {"v": 1})
        with pytest.raises(FileExistsError):
            snapshot.save("file", b"replacement", {"v": 2})
    assert snapshot.read("file") == (b"original", {"v": 1})


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/absolute",
        "../manifest.json",
        "folder/../item",
        r"..\outside",
        r"C:\outside",
        "C:relative",
        "item:stream",
        "//server/share/file",
    ],
)
def test_invalid_paths_are_rejected_for_save_and_read(
    tmp_path: Path, path: str
) -> None:
    repository = RawDataRepository(tmp_path)
    with repository.create_snapshot() as snapshot:
        with pytest.raises(ValueError):
            snapshot.save(path, b"data", {})
    with pytest.raises(ValueError):
        snapshot.read(path)


def test_link_to_external_directory_is_rejected(tmp_path: Path) -> None:
    root = tmp_path / "raw"
    outside = tmp_path / "outside"
    outside.mkdir()
    repository = RawDataRepository(root)
    with repository.create_snapshot() as snapshot:
        data = root / ".staging" / str(snapshot.id) / "data"
        try:
            (data / "link").symlink_to(outside, target_is_directory=True)
        except OSError as error:
            pytest.skip(f"Directory symlinks unavailable: {error}")
        with pytest.raises(ValueError):
            snapshot.save("link/item", b"raw", {})
        assert not (outside / "item").exists()
        snapshot.save("folder/item", b"raw", {})

    folder = root / str(snapshot.id) / "data/folder"
    folder.rename(folder.with_name("original"))
    folder.symlink_to(outside, target_is_directory=True)
    (outside / "item").write_bytes(b"other")
    with pytest.raises(ValueError):
        snapshot.read("folder/item")
