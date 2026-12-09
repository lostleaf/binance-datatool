from __future__ import annotations

from typing import TYPE_CHECKING

from binance_datatool.common import MarketType, infer_cm_info, infer_spot_info, infer_um_info

if TYPE_CHECKING:
    from binance_datatool.common import SymbolInfo


def infer_symbol_info(market_type: MarketType, symbol: str) -> SymbolInfo | None:
    """Return None when the raw archive symbol cannot be classified for this market."""
    match market_type:
        case MarketType.spot:
            return infer_spot_info(symbol)
        case MarketType.um:
            return infer_um_info(symbol)
        case MarketType.cm:
            return infer_cm_info(symbol)
