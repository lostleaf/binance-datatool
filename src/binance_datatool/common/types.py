from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from binance_datatool.common.enums import ContractType


@dataclass(slots=True)
class SymbolInfoBase:
    symbol: str  # Original input, including any settled suffix (e.g. "LUNAUSDT_SETTLED")
    base_asset: str
    quote_asset: str


@dataclass(slots=True)
class SpotSymbolInfo(SymbolInfoBase):
    is_leverage: bool  # True when the base is a leveraged token (e.g. BNBUP, BTCDOWN)
    is_stable_pair: bool  # True when both base and quote are in STABLECOINS


@dataclass(slots=True)
class UmSymbolInfo(SymbolInfoBase):
    contract_type: ContractType
    is_stable_pair: bool  # True when both base and quote are in STABLECOINS


@dataclass(slots=True)
class CmSymbolInfo(SymbolInfoBase):
    contract_type: ContractType


SymbolInfo = SpotSymbolInfo | UmSymbolInfo | CmSymbolInfo
