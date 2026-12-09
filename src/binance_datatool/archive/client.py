from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, TypeAlias
from urllib.parse import urlencode
from xml.etree import ElementTree

import aiohttp
from loguru import logger
from tenacity import AsyncRetrying, retry_if_exception_type, stop_after_attempt, wait_exponential

from binance_datatool.common import S3_HTTP_TIMEOUT_SECONDS, S3_LISTING_PREFIX
from binance_datatool.common.path import archive_path_parts, validate_interval
from binance_datatool.common.progress import ProgressEvent, make_reporter

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Sequence

    from binance_datatool.common.enums import DataFrequency, DataType, MarketType


def _build_prefix(
    market_type: MarketType,
    data_freq: DataFrequency,
    data_type: DataType,
) -> str:
    return "/".join(archive_path_parts(market_type, data_freq, data_type)) + "/"


def _build_listing_url(prefix: str, marker: str | None = None) -> str:
    query: dict[str, str] = {"delimiter": "/", "prefix": prefix}
    if marker is not None:
        query["marker"] = marker
    return f"{S3_LISTING_PREFIX}?{urlencode(query)}"


def _namespace(root: ElementTree.Element) -> str:
    return root.tag.rpartition("}")[0] + "}" if root.tag.startswith("{") else ""


def _required_text(element: ElementTree.Element, tag: str) -> str:
    text = element.findtext(tag)
    if text is None:
        msg = f"Missing S3 XML field: {tag}"
        raise ValueError(msg)
    return text.strip()


def _extract_prefixes(root: ElementTree.Element) -> list[str]:
    namespace = _namespace(root)
    return [
        _required_text(entry, f"{namespace}Prefix")
        for entry in root.findall(f"{namespace}CommonPrefixes")
    ]


def _extract_files(root: ElementTree.Element) -> list[ArchiveFile]:
    namespace = _namespace(root)
    key_tag = f"{namespace}Key"
    size_tag = f"{namespace}Size"
    modified_tag = f"{namespace}LastModified"
    return [
        ArchiveFile(
            key=_required_text(entry, key_tag),
            size=int(_required_text(entry, size_tag)),
            last_modified=datetime.fromisoformat(
                _required_text(entry, modified_tag).replace("Z", "+00:00")
            ),
        )
        for entry in root.findall(f"{namespace}Contents")
    ]


def _is_truncated(root: ElementTree.Element) -> bool:
    return root.findtext(f"{_namespace(root)}IsTruncated", "false").strip().lower() == "true"


def _next_marker(root: ElementTree.Element, *, file_listing: bool) -> str | None:
    namespace = _namespace(root)
    marker = root.findtext(f"{namespace}NextMarker")
    if marker and marker.strip():
        return marker.strip()
    if not file_listing:
        prefixes = root.findall(f"{namespace}CommonPrefixes")
        if prefixes:
            return _required_text(prefixes[-1], f"{namespace}Prefix")
    contents = root.findall(f"{namespace}Contents")
    return _required_text(contents[-1], f"{namespace}Key") if contents else None


def _extract_symbol(prefix: str) -> str:
    return prefix.rstrip("/").rsplit("/", maxsplit=1)[-1]


@dataclass(slots=True, frozen=True)
class ArchiveFile:
    """An S3 object key, size in bytes and timezone-aware last-modified time."""

    key: str
    size: int
    last_modified: datetime


SymbolListingResult: TypeAlias = tuple[list[ArchiveFile], str | None]


class ArchiveClient:
    """Set a per-request timeout in seconds. Enable trust_env to honor environment proxies."""

    def __init__(
        self,
        *,
        timeout_seconds: int | float = S3_HTTP_TIMEOUT_SECONDS,
        trust_env: bool = True,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.trust_env = trust_env

    def _create_session(self) -> aiohttp.ClientSession:
        timeout = aiohttp.ClientTimeout(total=self.timeout_seconds)
        return aiohttp.ClientSession(timeout=timeout, trust_env=self.trust_env)

    async def _fetch_xml(self, session: aiohttp.ClientSession, url: str) -> ElementTree.Element:
        async for attempt in AsyncRetrying(
            stop=stop_after_attempt(5),
            wait=wait_exponential(multiplier=1, min=1, max=8),
            retry=retry_if_exception_type((aiohttp.ClientError, asyncio.TimeoutError)),
            reraise=True,
        ):
            with attempt:
                async with session.get(url) as response:
                    response.raise_for_status()
                    text = await response.text()
                root = ElementTree.fromstring(text)
                if root.tag != f"{_namespace(root)}ListBucketResult":
                    msg = f"Unexpected S3 XML root: {root.tag}"
                    raise ValueError(msg)
                return root

        msg = "unreachable"
        raise RuntimeError(msg)

    async def _iter_listing_pages(
        self,
        session: aiohttp.ClientSession,
        prefix: str,
        *,
        file_listing: bool,
    ) -> AsyncIterator[ElementTree.Element]:
        marker: str | None = None
        while True:
            logger.debug("fetching listing page for prefix={} marker={}", prefix, marker)
            root = await self._fetch_xml(session, _build_listing_url(prefix, marker))
            yield root
            if not _is_truncated(root):
                break
            marker = _next_marker(root, file_listing=file_listing)
            if marker is None:
                break

    async def list_dir(self, session: aiohttp.ClientSession, prefix: str) -> list[str]:
        """Return child prefixes across all pages. The caller owns the session."""
        prefixes: list[str] = []
        async for root in self._iter_listing_pages(session, prefix, file_listing=False):
            prefixes.extend(_extract_prefixes(root))

        return prefixes

    async def list_files_in_dir(
        self,
        session: aiohttp.ClientSession,
        prefix: str,
    ) -> list[ArchiveFile]:
        """Return immediate child objects across all pages. The caller owns the session."""
        files: list[ArchiveFile] = []
        async for root in self._iter_listing_pages(session, prefix, file_listing=True):
            files.extend(_extract_files(root))

        return files

    async def list_symbols(
        self,
        market_type: MarketType,
        data_freq: DataFrequency,
        data_type: DataType,
    ) -> list[str]:
        """Return sorted symbol directory names using a session scoped to this call."""
        prefix = _build_prefix(market_type, data_freq, data_type)

        async with self._create_session() as session:
            child_prefixes = await self.list_dir(session, prefix)

        return sorted(_extract_symbol(prefix) for prefix in child_prefixes)

    async def list_symbol_files(
        self,
        market_type: MarketType,
        data_freq: DataFrequency,
        data_type: DataType,
        symbol: str,
        interval: str | None = None,
        *,
        session: aiohttp.ClientSession | None = None,
    ) -> list[ArchiveFile]:
        """List objects directly under the symbol (and interval for kline datasets).

        The caller owns a supplied session. When no session is supplied, the client opens
        and closes its own. An interval mismatch raises ValueError before the listing.
        """
        validate_interval(data_type, interval)
        prefix = (
            "/".join(archive_path_parts(market_type, data_freq, data_type, symbol, interval)) + "/"
        )

        if session is None:
            async with self._create_session() as local_session:
                return await self.list_files_in_dir(local_session, prefix)

        return await self.list_files_in_dir(session, prefix)

    async def list_symbol_files_batch(
        self,
        market_type: MarketType,
        data_freq: DataFrequency,
        data_type: DataType,
        symbols: Sequence[str],
        interval: str | None = None,
        *,
        progress_bar: bool = False,
    ) -> dict[str, SymbolListingResult]:
        """Share one session across symbols and return one outcome per distinct input key.

        Keys preserve the caller's casing and whitespace and appear in first-occurrence order.

        An empty directory yields ([], None). A failed listing yields ([], error), using the
        exception class name when its message is empty. Other symbols can still succeed.
        Cancellation propagates to the caller.
        """
        if not symbols:
            return {}

        async with self._create_session() as session:

            async def _one(symbol: str) -> tuple[str, list[ArchiveFile], str | None]:
                try:
                    files = await self.list_symbol_files(
                        market_type,
                        data_freq,
                        data_type,
                        symbol,
                        interval,
                        session=session,
                    )
                    return symbol, files, None
                except Exception as exc:
                    return symbol, [], str(exc) or type(exc).__name__

            coroutines = [_one(symbol) for symbol in symbols]
            outcomes: dict[str, SymbolListingResult] = {}
            with make_reporter(
                progress_bar,
                total=len(symbols),
                description="List files",
            ) as reporter:
                for coroutine in asyncio.as_completed(coroutines):
                    symbol, files, error = await coroutine
                    outcomes[symbol] = (files, error)
                    reporter.tick(ProgressEvent(name=symbol, ok=error is None))

        return {symbol: outcomes[symbol] for symbol in symbols}


async def list_symbols(
    market_type: MarketType,
    data_freq: DataFrequency,
    data_type: DataType,
) -> list[str]:
    """Return sorted symbol directory names using the default archive client."""
    return await ArchiveClient().list_symbols(market_type, data_freq, data_type)
