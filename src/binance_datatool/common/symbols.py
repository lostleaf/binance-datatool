from __future__ import annotations

import re

from binance_datatool.common.constants import (
    LEVERAGE_EXCLUDES,
    LEVERAGE_SUFFIXES,
    QUOTE_ASSETS,
    QUOTE_BASE_EXCLUDES,
    STABLECOINS,
)
from binance_datatool.common.enums import ContractType
from binance_datatool.common.types import CmSymbolInfo, SpotSymbolInfo, UmSymbolInfo

_SETTLED_SUFFIX_RE = re.compile(r"(?:_?SETTLED\d*)+$")


def _strip_settled_suffix(symbol: str) -> str:
    return _SETTLED_SUFFIX_RE.sub("", symbol)


def _should_skip_quote_match(symbol: str, quote: str) -> bool:
    rule = QUOTE_BASE_EXCLUDES.get(quote)
    if rule is None:
        return False

    fallback_quote, bases = rule
    return symbol.endswith(fallback_quote) and symbol[: -len(fallback_quote)] in bases


def infer_spot_info(symbol: str) -> SpotSymbolInfo | None:
    """Return None when no known quote suffix leaves a nonempty base."""

    cleaned = _strip_settled_suffix(symbol)
    for quote in QUOTE_ASSETS:
        if not cleaned.endswith(quote):
            continue

        base = cleaned[: -len(quote)]
        if not base:
            continue
        if _should_skip_quote_match(cleaned, quote):
            continue

        return SpotSymbolInfo(
            symbol=symbol,
            base_asset=base,
            quote_asset=quote,
            is_leverage=base.endswith(LEVERAGE_SUFFIXES) and base not in LEVERAGE_EXCLUDES,
            is_stable_pair=base in STABLECOINS and quote in STABLECOINS,
        )

    return None


def infer_um_info(symbol: str) -> UmSymbolInfo | None:
    """Return None when the base and quote cannot be inferred."""

    cleaned = _strip_settled_suffix(symbol)
    if "_" in cleaned:
        contract_type = ContractType.delivery
        cleaned = cleaned.split("_", maxsplit=1)[0]
    else:
        contract_type = ContractType.perpetual

    for quote in QUOTE_ASSETS:
        if not cleaned.endswith(quote):
            continue

        base = cleaned[: -len(quote)]
        if not base:
            continue
        if _should_skip_quote_match(cleaned, quote):
            continue

        return UmSymbolInfo(
            symbol=symbol,
            base_asset=base,
            quote_asset=quote,
            contract_type=contract_type,
            is_stable_pair=base in STABLECOINS and quote in STABLECOINS,
        )

    return None


def infer_cm_info(symbol: str) -> CmSymbolInfo | None:
    """Return None for names without a recognized USD contract suffix."""

    cleaned = _strip_settled_suffix(symbol)
    if "_" not in cleaned:
        return None

    underlying, suffix = cleaned.split("_", maxsplit=1)
    if suffix == "PERP":
        contract_type = ContractType.perpetual
    elif suffix.isdigit():
        contract_type = ContractType.delivery
    else:
        return None

    if not underlying.endswith("USD"):
        return None

    base = underlying[:-3]
    if not base:
        return None

    return CmSymbolInfo(
        symbol=symbol,
        base_asset=base,
        quote_asset="USD",
        contract_type=contract_type,
    )
