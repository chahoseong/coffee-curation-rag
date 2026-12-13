import shutil
import subprocess
import sysconfig

import pytest

from coffee_curation.ingestion.cli import main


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
