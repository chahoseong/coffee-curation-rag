import shutil
import subprocess
import sysconfig
from pathlib import Path

import httpx2
import pytest

from coffee_curation.ingestion.cli import main
from coffee_curation.ingestion.unspecialty import UnspecialtyRawDataRepository, pipeline


def test_no_arguments_print_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    output = capsys.readouterr()
    assert "coffee-ingestion" in output.out
    assert "--help" in output.out
    assert not output.err


@pytest.mark.parametrize("option", ["-h", "--help"])
def test_help(option: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main([option])
    assert exit_info.value.code == 0
    output = capsys.readouterr()
    assert "coffee-ingestion" in output.out
    assert "--help" in output.out
    assert not output.err


@pytest.mark.parametrize("argument", ["--invalid", "unknown", "--he"])
def test_invalid_argument(argument: str, capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main([argument])
    assert exit_info.value.code == 2
    output = capsys.readouterr()
    assert argument in output.err
    assert "coffee-ingestion" in output.err
    assert not output.out


@pytest.mark.parametrize(("argument", "status"), [("--help", 0), ("--invalid", 2)])
def test_console_script(argument: str, status: int) -> None:
    script = shutil.which("coffee-ingestion", path=sysconfig.get_path("scripts"))
    assert script is not None
    result = subprocess.run([script, argument], capture_output=True, text=True)
    assert result.returncode == status
    assert argument in (result.stderr if status else result.stdout)


@pytest.mark.parametrize(
    "args",
    [
        ["collect"],
        ["collect", "unknown"],
        ["index"],
        ["transform"],
        ["collect", "unspecialty", "--data-dir"],
        ["collect", "unspecialty", "--data", "x"],
        ["collect", "unspecialty", "--raw-root", "x"],
    ],
)
def test_invalid_command(
    args: list[str], capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        pipeline, "_create_client", lambda: pytest.fail("unexpected request")
    )
    with pytest.raises(SystemExit) as caught:
        main(args)
    assert caught.value.code == 2
    output = capsys.readouterr()
    assert "usage:" in output.err and not output.out


@pytest.mark.parametrize(
    "args", [["collect", "--help"], ["collect", "unspecialty", "--help"]]
)
def test_collect_help(args: list[str], capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as caught:
        main(args)
    assert caught.value.code == 0
    output = capsys.readouterr()
    assert "unspecialty" in output.out and not output.err
    if len(args) == 3:
        assert "--data-dir" in output.out and "data/raw" in output.out


@pytest.mark.parametrize("outcome", ["completed", "failed", "unpublished"])
@pytest.mark.parametrize("custom", [False, True])
def test_cli_snapshot(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    outcome: str,
    custom: bool,
) -> None:
    monkeypatch.chdir(tmp_path)
    args = ["collect", "unspecialty"]
    target = tmp_path / "data" / "raw"
    if custom:
        target = tmp_path / "custom dir"
        args.extend(["--data-dir", str(target)])
    base = "https://api.unspecialty.com/ai/"
    timestamp = "2025-01-01T00:00:00Z"
    calls = []

    def respond(request: httpx2.Request) -> httpx2.Response:
        calls.append(str(request.url))
        if len(calls) == 1:
            return httpx2.Response(
                200,
                json={
                    "generatedAt": timestamp,
                    "sources": [
                        {
                            "categories": [
                                {"slug": "blend", "file": base + "products/blend.json"}
                            ]
                        }
                    ],
                },
            )
        if outcome == "failed":
            return httpx2.Response(503, text="secret-error-body")
        return httpx2.Response(200, json={"generatedAt": timestamp, "products": []})

    client = httpx2.Client(transport=httpx2.MockTransport(respond))
    monkeypatch.setattr(pipeline, "_create_client", lambda: client)
    if outcome == "unpublished":

        def fail(*args: object) -> None:
            raise OSError("secret-error-body")

        monkeypatch.setattr(Path, "rename", fail)

    assert main(args) == (0 if outcome == "completed" else 1)
    output = capsys.readouterr()
    assert client.is_closed
    assert calls == [base + "catalog.json", base + "products/blend.json"]
    assert "secret-error-body" not in output.err + output.out
    snapshots = UnspecialtyRawDataRepository(target).list_snapshots()
    if outcome == "unpublished":
        assert not output.out and "storage_error" in output.err
        assert not snapshots
        return
    assert len(snapshots) == 1
    assert str(snapshots[0].snapshot_id) in output.out
    assert "Source: unspecialty" in output.out and "Scope: blend" in output.out
    assert "[completed] catalog.json" in output.out
    assert f"[{outcome}] products/blend.json" in output.out
    assert f"Snapshot status: {outcome}" in output.out
    if outcome == "failed":
        assert "http_error" in output.err and "503" in output.err
    else:
        assert not output.err
