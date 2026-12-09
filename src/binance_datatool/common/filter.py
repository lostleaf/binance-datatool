from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from binance_datatool.common.enums import MarketType

if TYPE_CHECKING:
    from collections.abc import Iterable

    from binance_datatool.common.enums import ContractType
    from binance_datatool.common.types import CmSymbolInfo, SpotSymbolInfo, UmSymbolInfo


@dataclass(slots=True)
class SpotSymbolFilter:
    quote_assets: frozenset[str] | None = None
    exclude_leverage: bool = False
    exclude_stable_pairs: bool = False

    def matches(self, info: SpotSymbolInfo) -> bool:
        """Require every enabled filter to match."""
        if self.quote_assets is not None and info.quote_asset not in self.quote_assets:
            return False
        if self.exclude_leverage and info.is_leverage:
            return False
        return not (self.exclude_stable_pairs and info.is_stable_pair)

    def __call__(self, infos: Iterable[SpotSymbolInfo]) -> list[SpotSymbolInfo]:
        """Return matching records in input order."""
        return [info for info in infos if self.matches(info)]


@dataclass(slots=True)
class UmSymbolFilter:
    quote_assets: frozenset[str] | None = None
    contract_type: ContractType | None = None
    exclude_stable_pairs: bool = False

    def matches(self, info: UmSymbolInfo) -> bool:
        """Require every enabled filter to match."""
        if self.quote_assets is not None and info.quote_asset not in self.quote_assets:
            return False
        if self.contract_type is not None and info.contract_type is not self.contract_type:
            return False
        return not (self.exclude_stable_pairs and info.is_stable_pair)

    def __call__(self, infos: Iterable[UmSymbolInfo]) -> list[UmSymbolInfo]:
        """Return matching records in input order."""
        return [info for info in infos if self.matches(info)]


@dataclass(slots=True)
class CmSymbolFilter:
    contract_type: ContractType | None = None

    def matches(self, info: CmSymbolInfo) -> bool:
        """Require every enabled filter to match."""
        return not (self.contract_type is not None and info.contract_type is not self.contract_type)

    def __call__(self, infos: Iterable[CmSymbolInfo]) -> list[CmSymbolInfo]:
        """Return matching records in input order."""
        return [info for info in infos if self.matches(info)]


SymbolFilter = SpotSymbolFilter | UmSymbolFilter | CmSymbolFilter


def build_symbol_filter(
    market_type: MarketType,
    *,
    quote_assets: frozenset[str] | None,
    exclude_leverage: bool,
    exclude_stable_pairs: bool,
    contract_type: ContractType | None,
) -> SymbolFilter | None:
    """Return None when no constraint applies to the requested market."""
    match market_type:
        case MarketType.spot:
            if quote_assets is None and not exclude_leverage and not exclude_stable_pairs:
                return None
            return SpotSymbolFilter(
                quote_assets=quote_assets,
                exclude_leverage=exclude_leverage,
                exclude_stable_pairs=exclude_stable_pairs,
            )
        case MarketType.um:
            if quote_assets is None and contract_type is None and not exclude_stable_pairs:
                return None
            return UmSymbolFilter(
                quote_assets=quote_assets,
                contract_type=contract_type,
                exclude_stable_pairs=exclude_stable_pairs,
            )
        case MarketType.cm:
            if contract_type is None:
                return None
            return CmSymbolFilter(contract_type=contract_type)
