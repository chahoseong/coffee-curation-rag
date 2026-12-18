"""All external responses in this module are synthetic."""

import json
import socket
from collections.abc import Callable, Iterator
from pathlib import Path
from uuid import UUID, uuid4

import httpx2
import pytest
from filelock import FileLock

from coffee_curation.ingestion.access import (
    Access,
    AccessError,
    HostBudget,
)
from coffee_curation.ingestion.cli import main
from coffee_curation.ingestion.collectors.bean_brothers import shop
from coffee_curation.ingestion.collectors.unspecialty import (
    all_beans,
    storefront,
    wolpick,
)
from coffee_curation.ingestion.contracts import Source
from coffee_curation.ingestion.models import (
    Captured,
    Discovered,
    Discovery,
    Event,
    Failed,
    Finished,
    Payload,
    Scope,
)
from coffee_curation.ingestion.pipeline import Request, run
from coffee_curation.ingestion.registry import SOURCES
from coffee_curation.ingestion.repository import NoUsableSnapshot, Repository, Writer

W = "unspecialty/wolpick"
U = "unspecialty/all-beans"
B = "bean-brothers/shop"
DETAIL = wolpick.BASE + "products/blend.json"


def test_offer_amount_is_not_surcharge() -> None:
    grind = "홀빈(분쇄하지 않음) : +23,000"
    text = "600g/홀빈(분쇄하지 않음) (+23,000원)"
    assert shop.selected_amount(text + " 39,000 원", grind) == "39,000"
    with pytest.raises(AccessError):
        shop.selected_amount(text, grind)


@pytest.fixture
def repo(tmp_path: Path) -> Repository:
    return Repository(tmp_path / "raw")


def listing(name: str = "blend", no: int = 11) -> dict[str, object]:
    return {
        "productNo": no,
        "categories": [{"slug": "blend", "count": 1, "file": DETAIL}],
        "products": [{"category": "blend", "code": "no12", "name": name}],
    }


def details(name: str = "blend", no: int = 11) -> dict[str, object]:
    return {
        "productNo": no,
        "category": "blend",
        "code": "no12",
        "name": name,
        "availability": {"available": False},
        "detail": {"story": []},
    }


def html(body: str) -> httpx2.Response:
    return httpx2.Response(
        200, content=body.encode(), headers={"content-type": "text/html; charset=utf-8"}
    )


def batch(
    repo: Repository,
    request: Request,
    handler: Callable[[httpx2.Request], httpx2.Response],
) -> dict[str, object]:
    with httpx2.Client(transport=httpx2.MockTransport(handler)) as client:
        return run(
            request,
            repo,
            client,
            HostBudget(repo.root, sleep=lambda _: None),
        )


def api(req: httpx2.Request) -> httpx2.Response:
    if str(req.url) == wolpick.CATALOG:
        return httpx2.Response(
            200,
            json={
                "sources": [
                    listing(),
                    listing("other", 12),
                    {
                        "productNo": 14,
                        "categories": [{"slug": "opepper-whole"}],
                        "products": [],
                    },
                ]
            },
        )
    assert str(req.url) == DETAIL
    return httpx2.Response(200, json={"products": [details(), details("other", 12)]})


def test_shared_file_immutable_offline(
    repo: Repository, monkeypatch: pytest.MonkeyPatch
) -> None:
    ids = []
    for _ in range(2):
        assert batch(repo, Request([W]), api)["exit_code"] == 0
        ids.append({m.snapshot_id for m in repo.list(W)})
    assert ids[0] < ids[1]

    def offline(*args: object) -> None:
        pytest.fail("network during replay")

    monkeypatch.setattr(socket, "socket", offline)
    m = repo.open(next(iter(ids[0]))).manifest
    assert m.discovery.observed == 2 and len(m.artifacts) == 2
    assert m.counts["excluded"] == 1
    for _ in range(2):
        raw = repo.open(m.snapshot_id).read("000002")
        assert json.loads(raw)["products"] == [details(), details("other", 12)]


@pytest.mark.parametrize("change", ["duplicate-code", "name", "missing-fields"])
def test_wolpick_preserves_product_variations(repo: Repository, change: str) -> None:
    source = listing()
    product = details()
    if change == "duplicate-code":
        source["categories"] = [
            {"slug": "blend", "count": 1, "file": DETAIL},
            {"slug": "goods"},
        ]
        source["products"] = [
            {"code": "no12", "name": "coffee kit", "category": "goods"},
            {"code": "no12", "name": "blend", "category": "blend"},
        ]
    elif change == "name":
        product["name"] = "renamed"
    else:
        del product["detail"], product["availability"]

    def respond(req: httpx2.Request) -> httpx2.Response:
        if str(req.url) == DETAIL:
            return httpx2.Response(200, json={"products": [product]})
        return httpx2.Response(200, json={"sources": [source]})

    assert batch(repo, Request([W]), respond)["exit_code"] == 0
    snapshot = repo.select(W).snapshot
    assert json.loads(snapshot.read("000001")) == {"sources": [source]}
    assert json.loads(snapshot.read("000002")) == {"products": [product]}


def test_counts_checked_per_file_even_when_total_matches(repo: Repository) -> None:
    source = listing()
    easy = wolpick.BASE + "products/easy.json"
    source["categories"] = [
        {"slug": "blend", "count": 1, "file": DETAIL},
        {"slug": "easy", "count": 1, "file": easy},
    ]
    source["products"] = [
        {"category": "blend", "code": "no1", "name": "blend"},
        {"category": "easy", "code": "no2", "name": "easy"},
    ]

    def respond(req: httpx2.Request) -> httpx2.Response:
        if str(req.url) == wolpick.CATALOG:
            return httpx2.Response(200, json={"sources": [source]})
        rows = [] if str(req.url) == easy else [details(), details("extra")]
        return httpx2.Response(200, json={"products": rows})

    assert batch(repo, Request([W]), respond)["exit_code"] == 1
    m = next(repo.list(W))
    assert m.discovery.observed == m.discovery.reported == 2
    assert m.status == "partial"
    assert [t.reason for t in m.tasks if t.role == "category"] == [
        "catalog-mismatch"
    ] * 2
    assert repo.open(m.snapshot_id, diagnostic=True).read("000002")


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ({"sources": []}, "complete"),
        ({}, "failed"),
        ({"sources": [listing()]}, "partial"),
    ],
)
def test_empty_or_missing(
    repo: Repository, data: dict[str, object], expected: str
) -> None:
    batch(
        repo,
        Request([W]),
        lambda r: (
            httpx2.Response(404)
            if str(r.url) == DETAIL
            else httpx2.Response(200, json=data)
        ),
    )
    assert next(repo.list()).status == expected


def shop_html(no: int) -> httpx2.Response:
    return html(
        f'<link rel="canonical" href="{shop.BB_DETAIL}{no}"><h1 class="item_detail_tit">상품</h1><div id="detail"><div class="detail_explain_box">설명</div></div>'
    )


def shop_listing(ids: list[int], total: int, next_page: int) -> httpx2.Response:
    links = "".join(
        f'<li class="goods_list_item"><div class="item_tit_box"><a href="?goods_view=1&goodsNo={i}"><p class="item_name">{"세트" if i == 1 else "원두"}</p></a></div></li>'
        for i in ids
    )
    return html(
        f'상품 {total} 개 {links}<li class="goods_list_item"></li><a href="?page={next_page}">page</a>'
    )


@pytest.mark.parametrize("total", [3, 4])
def test_pagination_before_filter(repo: Repository, total: int) -> None:
    def get(r: httpx2.Request) -> httpx2.Response:
        if str(r.url) == shop.SHOP:
            return shop_listing([1, 2], total, 2)
        if str(r.url) == shop.SHOP + "&page=2":
            return shop_listing([2, 3], total, 1)
        assert str(r.url) == shop.BB_DETAIL + "2"
        return shop_html(2)

    batch(repo, Request([B], limit=1), get)
    m = next(repo.list())
    assert m.status == ("complete" if total == 3 else "partial")
    assert m.counts["excluded"] == 2 and m.discovery.observed == 3
    assert len(m.artifacts) == 3
    with pytest.raises(ValueError):
        repo.open(m.snapshot_id)
    if total == 3:
        repo.open(m.snapshot_id, allow_sample=True)


@pytest.mark.parametrize("status", [200, 302, 403])
def test_invalid_page_and_isolation(repo: Repository, status: int) -> None:
    def get(r: httpx2.Request) -> httpx2.Response:
        if str(r.url) == shop.SHOP:
            return shop_listing([2], 1, 1)
        if str(r.url) == shop.BB_DETAIL + "2":
            return httpx2.Response(
                status,
                content=b"home",
                headers={
                    "Location": "https://example.invalid/",
                    "Content-Type": "text/html",
                },
            )
        return api(r)

    assert batch(repo, Request([B, W]), get)["exit_code"] == 1
    assert next(repo.list(B)).status == "partial"
    assert next(repo.list(W)).status == "complete"


def test_probe_leaves_no_snapshot(repo: Repository) -> None:
    assert batch(repo, Request([W], probe=True), api)["exit_code"] == 0
    assert not list(repo.root.rglob("*.bin")) and not list(repo.root.rglob("*.json"))


def test_existing_v1_retention_is_enforced(repo: Repository) -> None:
    batch(repo, Request([W]), api)
    m = next(repo.list())
    path = repo.root / W / "snapshots" / str(m.snapshot_id) / "manifest.json"
    data = json.loads(path.read_bytes())
    data.update(policy_ref="legacy-fixture", retain_until="2099-01-01T00:00:00Z")
    path.write_text(json.dumps(data))
    assert (
        json.loads(repo.open(m.snapshot_id).read("000001"))["sources"][0] == listing()
    )
    data["retain_until"] = "2001-01-01T00:00:00Z"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="retention expired"):
        repo.open(m.snapshot_id, diagnostic=True)


@pytest.mark.parametrize(
    "damage",
    [
        "hash",
        "missing",
        "escape",
        "missing-deadline",
        "parent",
        "counts",
        "identity",
        "version",
    ],
)
def test_reject_damage(repo: Repository, damage: str) -> None:
    batch(repo, Request([W]), api)
    m = next(repo.list())
    directory = repo.root / W / "snapshots" / str(m.snapshot_id)
    path = directory / "manifest.json"
    data = json.loads(path.read_bytes())
    artifact = directory / m.artifacts[0].path
    match damage:
        case "hash":
            artifact.write_bytes(b"x" * artifact.stat().st_size)
        case "missing":
            artifact.unlink()
        case "escape":
            data["artifacts"][0]["path"] = "../outside.bin"
        case "missing-deadline":
            del data["retain_until"]
        case "parent":
            data["tasks"][0]["parents"] = ["later"]
        case "counts":
            data["counts"]["failed"] = 5
        case "identity":
            data["snapshot_id"] = str(uuid4())
        case "version":
            data["manifest_version"] = 999
    path.write_text(json.dumps(data))
    with pytest.raises((ValueError, OSError)):
        repo.verify(m.snapshot_id)


def test_host_budget(repo: Repository) -> None:
    calls = []

    def retry(req: httpx2.Request) -> httpx2.Response:
        calls.append(req)
        return httpx2.Response(429, headers={"Retry-After": "3"})

    with httpx2.Client(transport=httpx2.MockTransport(retry)) as client:
        a = Access(
            client, HostBudget(repo.root, sleep=lambda _: None), all_beans.allowed
        )
        with pytest.raises(AccessError, match="disallowed"):
            a.get(all_beans.UNS_DETAIL + "23&uns_mcp_prod=no1")
        with pytest.raises(AccessError) as e:
            a.get(all_beans.ALL)
        assert e.value.attempts[0].wait_ms >= 3000
        with pytest.raises(AccessError, match="host-stopped"):
            a.get(all_beans.ALL)
    assert len(calls) == 2


def test_registered_source_accepts_multiple_features_via_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def mixed(access: Access, scope: Scope) -> Iterator[Event]:
        yield Discovered("start", "index", "catalog")
        yield Captured("start", Payload(b"one", "text/plain", {}))
        for feature in scope.features:
            yield Discovered(feature, feature, "777", ("start",))
            yield Captured(feature, Payload(feature.encode(), "text/plain", {}))
        yield Finished(Discovery(closed=True, basis="one", observed=1))

    monkeypatch.chdir(tmp_path)
    spec = Source(mixed, lambda _: False, "one", ("offers", "notes"))
    monkeypatch.setitem(SOURCES, "example/new", spec)
    assert (
        main(
            [
                "collect",
                "--source",
                "example/new",
                "--with",
                "notes",
                "--with",
                "offers",
            ]
        )
        == 0
    )
    repo = Repository()
    m = next(repo.list("example/new"))
    assert m.scope.features == ["notes", "offers"]
    snapshot = repo.open(m.snapshot_id)
    assert [snapshot.read(a.id) for a in m.artifacts] == [b"one", b"notes", b"offers"]


def test_interrupted(repo: Repository, monkeypatch: pytest.MonkeyPatch) -> None:
    def stop(access: Access, scope: Scope) -> Iterator[Event]:
        yield Discovered("index", "index", "start")
        yield Captured("index", Payload(b"one", "text/plain", {}))
        yield Discovered("second", "item", "2", ("index",))
        raise KeyboardInterrupt

    monkeypatch.setitem(SOURCES, "example/test", Source(stop, lambda _: False, "one"))
    assert batch(repo, Request(["example/test"]), api)["exit_code"] == 130
    m = next(repo.list())
    assert m.status == "partial" and m.counts["interrupted"] == 1


def test_locked_and_staging(repo: Repository, monkeypatch: pytest.MonkeyPatch) -> None:
    with FileLock(repo.root / "locks" / "unspecialty_wolpick.lock"):
        assert batch(repo, Request([W]), api)["exit_code"] == 1

    def fail(self: Writer, seq: int, p: Payload) -> None:
        raise OSError

    monkeypatch.setattr(Writer, "add", fail)
    assert batch(repo, Request([W]), api)["exit_code"] == 1
    assert list((repo.root / W / "staging").iterdir()) and not list(repo.list())


@pytest.mark.parametrize(
    "flags",
    [
        ["--limit", "0"],
        ["--source", U],
        ["--with", "option-dom"],
        ["--with", "webmcp"],
    ],
)
def test_cli_contract(flags: list[str]) -> None:
    with pytest.raises(SystemExit) as e:
        main(["collect", "--source", U, *flags])
    assert e.value.code == 2


def test_sensitive_body_never_written(repo: Repository) -> None:
    def sensitive(req: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(
            200, json={"sources": [], "access_token": "private-example"}
        )

    batch(repo, Request([W]), sensitive)
    m = next(repo.list())
    assert m.status == "failed" and not m.artifacts
    assert not any(
        b"private-example" in p.read_bytes()
        for p in repo.root.rglob("*")
        if p.is_file()
    )


def test_revocation(repo: Repository) -> None:
    batch(repo, Request([W]), api)
    m = next(repo.list())
    reader = repo.open(m.snapshot_id)
    (repo.root / W / "REVOKED").touch()
    with pytest.raises(ValueError):
        reader.read("000001")
    with pytest.raises(ValueError):
        repo.open(m.snapshot_id)
    assert batch(repo, Request([W], probe=True), api)["exit_code"] == 1


def test_cli_offline_replay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    store = Repository()
    batch(store, Request([W]), api)
    assert main(["snapshots", "--source", W]) == 0
    entry = json.loads(capsys.readouterr().out)
    assert main(["verify", "--snapshot", entry["snapshot_id"]]) == 0
    assert json.loads(capsys.readouterr().out)["verified"] is True


def test_transient_retry(repo: Repository) -> None:
    attempts = []

    def transient(req: httpx2.Request) -> httpx2.Response:
        attempts.append(str(req.url))
        if len(attempts) == 1:
            raise httpx2.ConnectError("network")
        if len(attempts) == 2:
            return httpx2.Response(503)
        return httpx2.Response(200, json={"sources": []})

    batch(repo, Request([W]), transient)
    m = next(repo.list())
    assert [a.result for a in m.tasks[0].attempts] == ["network-error", "503", "200"]
    assert m.status == "complete"


def test_collector_exception_does_not_block_next_source(
    repo: Repository, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(access: Access, scope: Scope) -> Iterator[Event]:
        raise RuntimeError("private failure detail")

    monkeypatch.setitem(
        SOURCES, "example/broken", Source(broken, lambda _: False, "single")
    )
    result = batch(repo, Request(["example/broken", W]), api)
    assert result["exit_code"] == 1
    assert "private failure" not in str(result)
    assert next(repo.list("example/broken")).status == "failed"
    assert next(repo.list(W)).status == "complete"


def test_select_latest_verified_source(
    repo: Repository, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Deliberately assign completion times independently of UUID and write order.
    def add(day: int) -> Path:
        before = {m.snapshot_id for m in repo.list(W)}
        batch(repo, Request([W]), api)
        m = next(m for m in repo.list(W) if m.snapshot_id not in before)
        folder = repo.root / W / "snapshots" / str(m.snapshot_id)
        edit(
            folder,
            started_at="2026-01-01T00:00:00Z",
            finished_at=f"2026-01-{day:02}T00:00:00Z",
        )
        return folder

    def edit(folder: Path, **changes: object) -> None:
        path = folder / "manifest.json"
        data = json.loads(path.read_bytes())
        data.update(changes)
        path.write_text(json.dumps(data))

    good = add(2)
    older = add(1)
    broken = add(4)
    expired = add(5)
    malformed = add(6)
    edit(expired, retain_until="2000-01-01T00:00:00Z")
    (malformed / "manifest.json").write_bytes(b"{")
    (broken / "artifacts" / "000001.bin").write_bytes(b"broken")

    def offline(*args: object) -> None:
        pytest.fail("network during selection")

    monkeypatch.setattr(socket, "socket", offline)

    result = repo.select(W)
    assert str(result.snapshot.manifest.snapshot_id) == good.name
    assert result.skipped == {
        malformed.name: "invalid-manifest",
        broken.name: "verification-failed",
        expired.name: "expired",
    }
    assert (
        str(repo.select(W, UUID(older.name)).snapshot.manifest.snapshot_id)
        == older.name
    )
    edit(older, finished_at="2026-01-02T00:00:00Z")
    assert repo.select(W).snapshot.manifest.snapshot_id == max(
        UUID(older.name), UUID(good.name)
    )
    with pytest.raises(ValueError):
        repo.select(W, UUID(broken.name))
    with pytest.raises(ValueError, match="source mismatch"):
        repo.select(B, UUID(good.name))
    with pytest.raises(NoUsableSnapshot):
        repo.select(B)
    (repo.root / W / "REVOKED").touch()
    with pytest.raises(ValueError, match="suspended"):
        repo.select(W)


def test_selection_skips_partial_and_sample(repo: Repository) -> None:
    def respond(r: httpx2.Request) -> httpx2.Response:
        if str(r.url) == shop.SHOP:
            return shop_listing([2, 3], 2, 1)
        return shop_html(2)

    batch(repo, Request([B], limit=1), respond)
    batch(repo, Request([B]), respond)
    batch(repo, Request([B]), lambda _: html("<div>invalid listing</div>"))
    with pytest.raises(NoUsableSnapshot) as failure:
        repo.select(B)
    assert sorted(failure.value.skipped.values()) == ["failed", "partial", "sample"]
    for m in repo.list(B):
        with pytest.raises(ValueError):
            repo.select(B, m.snapshot_id)


def test_select_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.chdir(tmp_path)
    repo = Repository()
    command = ["select", "--source", W]
    assert main(command) == 1
    assert json.loads(capsys.readouterr().out)["error"] == "no-usable-snapshot"
    batch(repo, Request([W]), api)
    assert main(command) == 0
    picked = json.loads(capsys.readouterr().out)
    assert picked["snapshot_id"] == str(next(repo.list(W)).snapshot_id)
    assert main([*command, "--snapshot", picked["snapshot_id"]]) == 0
    assert json.loads(capsys.readouterr().out) == picked


IMAGE = "https://unspecialty.com/web/upload/NNEditor/20260329/coffee.jpg"


@pytest.mark.parametrize(
    "failure", ["", "image", "truncated", "offer", "detail", "repeated", "invalid-end"]
)
def test_numbered_pages_and_independent_products(
    repo: Repository, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    seen: list[str] = []
    attempts = []

    def listing_page(*numbers: str) -> httpx2.Response:
        items = "".join(
            f'<li class="hidden-product-item"><span class="pno">{x}</span></li>'
            for x in numbers
        )
        return html(
            f'<div id="product-data-source">{items}</div><div data-island="all-beans-page"></div>'
        )

    def respond(r: httpx2.Request) -> httpx2.Response:
        u = str(r.url)
        if u == all_beans.ALL:
            return listing_page("1")
        if u == all_beans.ALL + "&page=2":
            return listing_page("1", "2")
        if u == all_beans.ALL + "&page=3":
            if failure == "repeated":
                return listing_page("1", "2")
            if failure == "invalid-end":
                return html("<div>error</div>")
            return listing_page()
        assert u == IMAGE
        attempts.append(u)
        if len(attempts) == 1:
            return httpx2.Response(503)
        if failure == "image":
            return html("error")
        return httpx2.Response(
            200,
            content=b"\xff\xd8\xffsample"
            + (b"" if failure == "truncated" else b"\xff\xd9"),
            headers={"content-type": "image/jpeg"},
        )

    def observe(a: Access, ref: str) -> storefront.Product | Failed:
        seen.append(ref)
        if failure == "detail" and ref == "1":
            return Failed(ref, "product-identity")
        url = all_beans.UNS_DETAIL + ref
        result = storefront.Product(
            storefront.dom(f'<img src="{IMAGE}">', url), [IMAGE]
        )
        if failure == "offer" and ref == "1":
            result.offer_error = "invalid-offer"
        else:
            result.offers.append(storefront.dom("<span>sold out</span>", url))
        return result

    monkeypatch.setattr(all_beans, "observe", observe)
    batch(repo, Request([U]), respond)
    assert seen == ["1", "2"] and attempts == [IMAGE, IMAGE]
    m = next(repo.list(U))
    assert m.status == ("partial" if failure else "complete")
    assert m.discovery.observed == 2
    (image,) = [t for t in m.tasks if t.role == "image"]
    assert image.ref == IMAGE and image.parents == (
        ["2"] if failure == "detail" else ["1", "2"]
    )
    assert [t.result for t in image.attempts] == ["503", "200"]
    if not failure:
        assert image.artifact_id
        assert (
            repo.select(U).snapshot.read(image.artifact_id)
            == b"\xff\xd8\xffsample\xff\xd9"
        )
    else:
        with pytest.raises(NoUsableSnapshot):
            repo.select(U)
        assert any(t.role == "product" and t.status == "succeeded" for t in m.tasks)
        repo.open(m.snapshot_id, diagnostic=True)
