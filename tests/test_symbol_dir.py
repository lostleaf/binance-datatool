from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from binance_datatool.archive import SymbolArchiveDir, create_symbol_archive_dir
from binance_datatool.archive.symbol_dir import collect_markers_by_zip
from binance_datatool.common import DataFrequency, DataType, MarketType

if TYPE_CHECKING:
    from collections import Counter


def _write_verify_pair(base_dir: Path, name: str) -> Path:
    zip_path = base_dir / name
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    zip_path.write_bytes(b"zip-bytes")
    (base_dir / f"{name}.CHECKSUM").write_text("checksum  placeholder\n", encoding="utf-8")
    return zip_path


@pytest.mark.parametrize(
    ("market_type", "data_freq", "data_type", "symbol", "interval", "expected"),
    [
        (
            MarketType.spot,
            DataFrequency.daily,
            DataType.klines,
            "BTCUSDT",
            "1m",
            Path("data/spot/daily/klines/BTCUSDT/1m"),
        ),
        (
            MarketType.um,
            DataFrequency.monthly,
            DataType.funding_rate,
            "BTCUSDT",
            None,
            Path("data/futures/um/monthly/fundingRate/BTCUSDT"),
        ),
        (
            MarketType.cm,
            DataFrequency.daily,
            DataType.metrics,
            "BTCUSD_PERP",
            None,
            Path("data/futures/cm/daily/metrics/BTCUSD_PERP"),
        ),
    ],
)
def test_create_symbol_archive_dir_builds_expected_path(
    tmp_path: Path,
    market_type: MarketType,
    data_freq: DataFrequency,
    data_type: DataType,
    symbol: str,
    interval: str | None,
    expected: Path,
) -> None:
    dir_obj = create_symbol_archive_dir(
        tmp_path,
        market_type,
        data_freq,
        data_type,
        symbol,
        interval,
    )

    assert dir_obj.path == tmp_path / expected


MARKER_CASES = [
    (".0.verified", True),
    (".123.verified", True),
    (".000123.verified", True),
    (".verified", False),
    ("..verified", False),
    (".bad.verified", False),
    (".bad.extra.verified", False),
    (".-1.verified", False),
    (".+123.verified", False),
    (".1_000.verified", False),
    (".１２３.verified", False),
    (". 123.verified", False),
    (".123.verified.bak", False),
]


@pytest.mark.parametrize(("suffix", "valid"), MARKER_CASES)
def test_scan_accepts_only_ascii_timestamp_markers(
    tmp_path: Path, suffix: str, valid: bool
) -> None:
    path = _write_verify_pair(tmp_path, "sample.[12].zip")
    mtime = 0 if suffix == ".0.verified" else 123
    os.utime(path, (mtime, mtime))
    os.utime(tmp_path / "sample.[12].zip.CHECKSUM", (mtime, mtime))
    (tmp_path / f"{path.name}{suffix}").touch()
    (tmp_path / "sample.1.zip.999.verified").touch()

    result = SymbolArchiveDir(tmp_path).scan()

    assert result.skipped == int(valid)
    assert result.to_verify == ([] if valid else [path])


@pytest.mark.parametrize(("suffix", "valid"), MARKER_CASES)
@pytest.mark.parametrize("operation", ["single", "batch_one", "batch_many"])
def test_clear_markers_only_removes_matching_targets(
    tmp_path: Path, suffix: str, valid: bool, operation: str
) -> None:
    directory = SymbolArchiveDir(tmp_path)
    name = "sample.[12].zip"
    marker = tmp_path / f"{name}{suffix}"
    neighbor = tmp_path / "sample.1.zip.999.verified"
    other = tmp_path / "other.zip.456.verified"
    valid_marker = tmp_path / f"{name}.42.verified"
    for path in (marker, neighbor, other, valid_marker):
        path.touch()

    if operation == "single":
        directory.clear_markers(name)
    elif operation == "batch_one":
        directory.clear_markers_many([name])
    else:
        directory.clear_markers_many([name, "other.zip"])

    assert not valid_marker.exists()
    assert marker.exists() is not valid
    assert neighbor.exists()
    assert other.exists() is (operation != "batch_many")


@pytest.mark.parametrize(
    ("zip_mtime", "checksum_mtime", "expected"),
    [
        (1000.9, 1000.1, 1001),
        (1000.1, 1000.9, 1001),
    ],
)
def test_max_source_mtime_uses_newer_source_mtime(
    tmp_path: Path,
    zip_mtime: float,
    checksum_mtime: float,
    expected: int,
) -> None:
    dir_obj = SymbolArchiveDir(tmp_path)
    zip_path = _write_verify_pair(tmp_path, "sample.zip")
    checksum_path = tmp_path / "sample.zip.CHECKSUM"
    os.utime(zip_path, (zip_mtime, zip_mtime))
    os.utime(checksum_path, (checksum_mtime, checksum_mtime))

    assert dir_obj.max_source_mtime("sample.zip") == expected


def test_write_marker_creates_fresh_timestamped_marker(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dir_obj = SymbolArchiveDir(tmp_path)
    _write_verify_pair(tmp_path, "sample.zip")
    zip_path = tmp_path / "sample.zip"
    checksum_path = tmp_path / "sample.zip.CHECKSUM"
    os.utime(zip_path, (1000.1, 1000.1))
    os.utime(checksum_path, (1000.9, 1000.9))
    monkeypatch.setattr("binance_datatool.archive.symbol_dir.time.time", lambda: 1000.0)

    dir_obj.write_marker("sample.zip")

    markers = list(tmp_path.glob("sample.zip.*.verified"))
    assert len(markers) == 1
    timestamp = int(markers[0].name.removeprefix("sample.zip.").removesuffix(".verified"))
    assert timestamp >= dir_obj.max_source_mtime("sample.zip")


def test_is_marker_fresh_returns_true_when_timestamp_equals_source_mtime(tmp_path: Path) -> None:
    dir_obj = SymbolArchiveDir(tmp_path)
    zip_path = _write_verify_pair(tmp_path, "sample.zip")
    os.utime(zip_path, (1000.0, 1000.0))
    os.utime(tmp_path / "sample.zip.CHECKSUM", (1000.0, 1000.0))

    assert dir_obj.is_marker_fresh("sample.zip", [1000]) is True


def test_is_marker_fresh_returns_true_when_timestamp_is_newer(tmp_path: Path) -> None:
    dir_obj = SymbolArchiveDir(tmp_path)
    zip_path = _write_verify_pair(tmp_path, "sample.zip")
    os.utime(zip_path, (1000.0, 1000.0))
    os.utime(tmp_path / "sample.zip.CHECKSUM", (1000.0, 1000.0))

    assert dir_obj.is_marker_fresh("sample.zip", [999, 1001]) is True


def test_is_marker_fresh_returns_false_when_all_timestamps_are_older(tmp_path: Path) -> None:
    dir_obj = SymbolArchiveDir(tmp_path)
    zip_path = _write_verify_pair(tmp_path, "sample.zip")
    os.utime(zip_path, (1000.9, 1000.9))
    os.utime(tmp_path / "sample.zip.CHECKSUM", (1000.9, 1000.9))

    assert dir_obj.is_marker_fresh("sample.zip", [1000]) is False


def test_is_marker_fresh_returns_false_for_empty_timestamps(tmp_path: Path) -> None:
    dir_obj = SymbolArchiveDir(tmp_path)
    _write_verify_pair(tmp_path, "sample.zip")

    assert dir_obj.is_marker_fresh("sample.zip", []) is False


def test_discard_failed_removes_zip_and_checksum(tmp_path: Path) -> None:
    dir_obj = SymbolArchiveDir(tmp_path)
    zip_path = _write_verify_pair(tmp_path, "failed.zip")
    checksum_path = tmp_path / "failed.zip.CHECKSUM"

    dir_obj.discard_failed("failed.zip")

    assert not zip_path.exists()
    assert not checksum_path.exists()


def test_remove_orphan_checksum_deletes_only_target_checksum(tmp_path: Path) -> None:
    dir_obj = SymbolArchiveDir(tmp_path)
    target = tmp_path / "missing.zip.CHECKSUM"
    other = tmp_path / "keep.zip.CHECKSUM"
    target.write_text("checksum", encoding="utf-8")
    other.write_text("checksum", encoding="utf-8")

    dir_obj.remove_orphan_checksum("missing.zip.CHECKSUM")

    assert not target.exists()
    assert other.exists()


def test_scan_classifies_fresh_stale_legacy_and_plain_files(tmp_path: Path) -> None:
    dir_obj = SymbolArchiveDir(tmp_path)
    fresh = _write_verify_pair(tmp_path, "fresh.zip")
    stale = _write_verify_pair(tmp_path, "stale.zip")
    legacy = _write_verify_pair(tmp_path, "legacy.zip")
    plain = _write_verify_pair(tmp_path, "plain.zip")

    fresh_marker = tmp_path / f"fresh.zip.{int(fresh.stat().st_mtime) + 10}.verified"
    stale_marker = tmp_path / f"stale.zip.{int(stale.stat().st_mtime) - 10}.verified"
    legacy_marker = tmp_path / "legacy.zip.verified"
    fresh_marker.write_text("", encoding="utf-8")
    stale_marker.write_text("", encoding="utf-8")
    legacy_marker.write_text("", encoding="utf-8")

    result = dir_obj.scan()

    assert result.skipped == 1
    assert result.to_verify == [legacy, plain, stale]
    assert result.orphan_zips == []
    assert result.orphan_checksums == []


def test_scan_detects_orphan_zip_and_checksum(tmp_path: Path) -> None:
    dir_obj = SymbolArchiveDir(tmp_path)
    orphan_zip = tmp_path / "orphan.zip"
    orphan_zip.write_bytes(b"zip-only")
    orphan_checksum = tmp_path / "missing.zip.CHECKSUM"
    orphan_checksum.write_text("checksum", encoding="utf-8")

    result = dir_obj.scan()

    assert result.to_verify == []
    assert result.skipped == 0
    assert result.orphan_zips == [orphan_zip]
    assert result.orphan_checksums == [orphan_checksum]


@pytest.mark.parametrize(
    ("zip_mtime", "checksum_mtime", "timestamps", "skipped"),
    [
        (1000.1, 1000.9, [1000], 0),
        (1000.9, 1000.1, [1000], 0),
        (1000.1, 1000.9, [999, 1001], 1),
        (1000.9, 1000.1, [1001], 1),
        (1001.0, 1001.0, [1001], 1),
    ],
)
def test_scan_preserves_marker_freshness_boundary(
    tmp_path: Path,
    zip_mtime: float,
    checksum_mtime: float,
    timestamps: list[int],
    skipped: int,
) -> None:
    zip_path = _write_verify_pair(tmp_path, "sample.zip")
    os.utime(zip_path, (zip_mtime, zip_mtime))
    os.utime(tmp_path / "sample.zip.CHECKSUM", (checksum_mtime, checksum_mtime))
    for timestamp in timestamps:
        (tmp_path / f"sample.zip.{timestamp}.verified").touch()

    result = SymbolArchiveDir(tmp_path).scan()

    assert result.skipped == skipped
    assert result.to_verify == ([] if skipped else [zip_path])


def test_scan_missing_directory_returns_empty_result(tmp_path: Path) -> None:
    result = SymbolArchiveDir(tmp_path / "missing").scan()

    assert result.to_verify == []
    assert result.skipped == 0
    assert result.orphan_zips == []
    assert result.orphan_checksums == []


def test_collect_markers_by_zip_returns_empty_for_no_markers(tmp_path: Path) -> None:
    zip_path = _write_verify_pair(tmp_path, "a.zip")

    assert collect_markers_by_zip([zip_path]) == {}


@pytest.mark.parametrize(("suffix", "valid"), MARKER_CASES)
def test_collect_markers_by_zip_matches_literal_basename(
    tmp_path: Path, suffix: str, valid: bool
) -> None:
    target = tmp_path / "sample.[12].zip"
    marker = tmp_path / f"{target.name}{suffix}"
    marker.touch()
    (tmp_path / "sample.1.zip.999.verified").touch()

    assert collect_markers_by_zip([target]) == ({target: [marker]} if valid else {})


@pytest.mark.parametrize("count", [1, 24])
def test_batch_marker_operations_scan_each_directory_once(
    tmp_path: Path, directory_scans: Counter[Path], count: int
) -> None:
    directories = [tmp_path / "BTCUSDT", tmp_path / "ETHUSDT"]
    names = [f"sample-{index}.zip" for index in range(count)]
    expected = {}
    for directory in directories:
        directory.mkdir()
        for name in names:
            marker = directory / f"{name}.123.verified"
            marker.touch()
            (directory / f"{name}.bad.verified").touch()
            expected[directory / name] = [marker]

    assert collect_markers_by_zip(list(expected)) == expected
    assert directory_scans == dict.fromkeys(directories, 1)

    directory_scans.clear()
    for directory in directories:
        SymbolArchiveDir(directory).clear_markers_many(names)
    assert directory_scans == dict.fromkeys(directories, 1)
    for path, (marker,) in expected.items():
        assert not marker.exists()
        assert path.with_suffix(".zip.bad.verified").exists()
