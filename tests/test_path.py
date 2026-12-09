from __future__ import annotations

from pathlib import Path

import pytest

from binance_datatool.common.path import ArchiveHomeNotConfiguredError, resolve_archive_home


def test_resolve_archive_home_prefers_cli_override(monkeypatch) -> None:
    monkeypatch.setenv("BINANCE_DATATOOL_ARCHIVE_HOME", "/env/home")

    result = resolve_archive_home(Path("~/cli-home"))

    assert result == Path("~/cli-home").expanduser()


def test_resolve_archive_home_falls_back_to_environment(monkeypatch) -> None:
    monkeypatch.setenv("BINANCE_DATATOOL_ARCHIVE_HOME", "~/env-home")

    result = resolve_archive_home()

    assert result == Path("~/env-home").expanduser()


def test_resolve_archive_home_raises_when_unconfigured(monkeypatch) -> None:
    monkeypatch.delenv("BINANCE_DATATOOL_ARCHIVE_HOME", raising=False)

    with pytest.raises(ArchiveHomeNotConfiguredError):
        resolve_archive_home()
