from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from binance_datatool.common.enums import DataFrequency, DataType, MarketType

ARCHIVE_HOME_ENV_VAR = "BINANCE_DATATOOL_ARCHIVE_HOME"


class ArchiveHomeNotConfiguredError(ValueError):
    """Raised when a command needs an archive home but none was configured."""


def resolve_archive_home(override: str | Path | None = None) -> Path:
    """Expand ~ in the override or BINANCE_DATATOOL_ARCHIVE_HOME.

    Raise ArchiveHomeNotConfiguredError if neither supplies a path.
    """
    if override is not None:
        return Path(override).expanduser()

    env_value = os.getenv(ARCHIVE_HOME_ENV_VAR)
    if env_value:
        return Path(env_value).expanduser()

    msg = (
        "BINANCE_DATATOOL_ARCHIVE_HOME not configured.\n"
        "Set the BINANCE_DATATOOL_ARCHIVE_HOME environment variable or use --archive-home to specify "
        "where data files should be stored."
    )
    raise ArchiveHomeNotConfiguredError(msg)


def archive_path_parts(
    market_type: MarketType,
    data_freq: DataFrequency,
    data_type: DataType,
    symbol: str | None = None,
    interval: str | None = None,
) -> tuple[str, ...]:
    """Components shared by S3 keys and local paths. Call validate_interval separately."""
    parts = ("data", market_type.s3_path, data_freq.value, data_type.value)
    if symbol is not None:
        parts += (symbol,)
    if interval is not None:
        parts += (interval,)
    return parts


def validate_interval(data_type: DataType, interval: str | None) -> None:
    """Raise ValueError for a missing kline interval or an interval on any other dataset."""
    if data_type.has_interval_layer and interval is None:
        msg = "interval is required for kline-class data_type"
        raise ValueError(msg)
    if not data_type.has_interval_layer and interval is not None:
        msg = "interval is not applicable to non-kline data_type"
        raise ValueError(msg)
