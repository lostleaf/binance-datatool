from __future__ import annotations

from typing import TYPE_CHECKING

from loguru import logger

from binance_datatool.archive import ArchiveClient
from binance_datatool.common.path import validate_interval

from .results import ListFilesResult, SymbolListFilesResult

if TYPE_CHECKING:
    from collections.abc import Sequence

    from binance_datatool.common import DataFrequency, DataType, MarketType


class ArchiveListFilesWorkflow:
    """Isolate per-symbol listing failures and preserve the supplied symbol order."""

    def __init__(
        self,
        market_type: MarketType,
        data_freq: DataFrequency,
        data_type: DataType,
        symbols: Sequence[str],
        interval: str | None = None,
        progress_bar: bool = False,
        client: ArchiveClient | None = None,
    ) -> None:
        """Raise ValueError before I/O if the interval does not match the dataset layout."""
        validate_interval(data_type, interval)

        self.market_type = market_type
        self.data_freq = data_freq
        self.data_type = data_type
        self.symbols = list(symbols)
        self.interval = interval
        self.progress_bar = progress_bar
        self.client = client or ArchiveClient()

    async def run(self) -> ListFilesResult:
        logger.info(
            "listing {} symbols for market_type={} data_freq={} data_type={} interval={}",
            len(self.symbols),
            self.market_type.value,
            self.data_freq.value,
            self.data_type.value,
            self.interval,
        )

        outcomes = await self.client.list_symbol_files_batch(
            self.market_type,
            self.data_freq,
            self.data_type,
            self.symbols,
            self.interval,
            progress_bar=self.progress_bar,
        )
        per_symbol = [
            SymbolListFilesResult(symbol=symbol, files=files, error=error)
            for symbol, (files, error) in outcomes.items()
        ]
        result = ListFilesResult(per_symbol=per_symbol)
        logger.info(
            "listed files: requested_symbols={} successful_symbols={} failed_symbols={} "
            "total_remote_files={}",
            result.requested_symbols,
            result.successful_symbols,
            result.failed_symbols,
            result.total_remote_files,
        )
        return result
