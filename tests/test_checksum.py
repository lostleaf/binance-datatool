from __future__ import annotations

from pathlib import Path

import pytest

from binance_datatool.archive import calc_sha256, read_expected_checksum, verify_single_file


def test_calc_sha256() -> None:
    zip_path = Path("tests/data/BTCUSDT-1m-2020-01-01.zip")

    assert (
        calc_sha256(zip_path) == "dd579c62368ded93d3f01a1904575b932279e32936e181c062763e605793c1c2"
    )


def test_read_expected_checksum() -> None:
    zip_path = Path("tests/data/BTCUSDT-1m-2020-01-01.zip")

    assert (
        read_expected_checksum(zip_path)
        == "dd579c62368ded93d3f01a1904575b932279e32936e181c062763e605793c1c2"
    )


def test_verify_single_file_passes() -> None:
    zip_path = Path("tests/data/BTCUSDT-1m-2020-01-01.zip")

    result = verify_single_file(zip_path)

    assert result.zip_path == zip_path
    assert result.passed is True
    assert result.detail == ""


def test_verify_single_file_accepts_uppercase_checksum(tmp_path: Path) -> None:
    zip_path = tmp_path / "file.zip"
    zip_path.write_bytes(b"archive payload")
    digest = calc_sha256(zip_path).upper()
    (tmp_path / "file.zip.CHECKSUM").write_text(f"{digest}  file.zip\n", encoding="utf-8")

    assert verify_single_file(zip_path).passed


def test_verify_single_file_fails(tmp_path) -> None:
    zip_path = tmp_path / "BTCUSDT-1m-2020-01-01.zip"
    zip_path.write_bytes(b"not the sample payload")
    (tmp_path / "BTCUSDT-1m-2020-01-01.zip.CHECKSUM").write_text(
        "dd579c62368ded93d3f01a1904575b932279e32936e181c062763e605793c1c2  "
        "BTCUSDT-1m-2020-01-01.zip\n",
        encoding="utf-8",
    )

    result = verify_single_file(zip_path)

    assert result.zip_path == zip_path
    assert result.passed is False
    assert result.detail
    assert zip_path.exists()
    assert zip_path.with_suffix(".zip.CHECKSUM").exists()


@pytest.mark.parametrize(
    "content",
    [b"", b" \n\t", b"not-a-checksum file.zip", b"abc file.zip", b"g" * 64, b"\xff"],
)
def test_verify_single_file_reports_invalid_checksum(tmp_path, content: bytes) -> None:
    zip_path = tmp_path / "file.zip"
    zip_path.write_bytes(b"archive payload")
    checksum_path = tmp_path / "file.zip.CHECKSUM"
    checksum_path.write_bytes(content)

    result = verify_single_file(zip_path)

    assert result.zip_path == zip_path
    assert result.passed is False
    assert "invalid" in result.detail.lower()
    assert str(checksum_path) in result.detail
