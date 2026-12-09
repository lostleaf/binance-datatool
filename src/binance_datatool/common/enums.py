from enum import StrEnum

__all__ = ["ContractType", "DataFrequency", "DataType", "MarketType"]


class MarketType(StrEnum):
    spot = "spot"
    um = "um"  # USDⓈ-M perpetual and delivery futures
    cm = "cm"  # COIN-M perpetual and delivery futures

    @property
    def s3_path(self) -> str:
        """Relative market path, including the futures/ prefix for UM and CM."""
        if self is MarketType.spot:
            return "spot"
        return f"futures/{self.value}"


class DataFrequency(StrEnum):
    """Calendar partition of an archive file."""

    daily = "daily"
    monthly = "monthly"


class DataType(StrEnum):
    """Enum values match the case-sensitive dataset names in S3 keys."""

    klines = "klines"
    agg_trades = "aggTrades"
    trades = "trades"
    funding_rate = "fundingRate"
    book_depth = "bookDepth"
    book_ticker = "bookTicker"
    index_price_klines = "indexPriceKlines"
    mark_price_klines = "markPriceKlines"
    premium_index_klines = "premiumIndexKlines"
    metrics = "metrics"
    liquidation_snapshot = "liquidationSnapshot"

    @property
    def has_interval_layer(self) -> bool:
        """Whether files live in an interval subdirectory below the symbol."""
        return self in {
            DataType.klines,
            DataType.index_price_klines,
            DataType.mark_price_klines,
            DataType.premium_index_klines,
        }


class ContractType(StrEnum):
    perpetual = "perpetual"  # No expiry date; position stays open until closed
    delivery = "delivery"  # Expires on a fixed settlement date (e.g. 240927)
