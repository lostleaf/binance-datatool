from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

from binance_datatool.common import S3_DOWNLOAD_PREFIX

if TYPE_CHECKING:
    from pathlib import Path

    from binance_datatool.archive import ArchiveFile
    from binance_datatool.common import SymbolInfo


@dataclass(slots=True)
class ListSymbolsResult:
    """raw_symbols retains archive order across all three classification buckets."""

    matched: list[SymbolInfo]
    inference_failures: list[str]
    filtered_out: list[SymbolInfo]
    raw_symbols: list[str] = field(default_factory=list)

    @property
    def matched_symbols(self) -> int:
        return len(self.matched)

    @property
    def filtered_out_symbols(self) -> int:
        return len(self.filtered_out)

    @property
    def inference_failure_count(self) -> int:
        return len(self.inference_failures)

    @property
    def total_raw_symbols(self) -> int:
        """Count all three classification buckets, including when raw_symbols was omitted."""
        return self.matched_symbols + self.filtered_out_symbols + self.inference_failure_count


@dataclass(slots=True)
class SymbolListFilesResult:
    """An empty files list with error=None denotes success. Failures carry a nonempty diagnostic."""

    symbol: str
    files: list[ArchiveFile]
    error: str | None = None


@dataclass(slots=True)
class ListFilesResult:
    per_symbol: list[SymbolListFilesResult]

    @property
    def requested_symbols(self) -> int:
        return len(self.per_symbol)

    @property
    def has_failures(self) -> bool:
        return any(entry.error is not None for entry in self.per_symbol)

    @property
    def failed_symbols(self) -> int:
        return sum(entry.error is not None for entry in self.per_symbol)

    @property
    def successful_symbols(self) -> int:
        return self.requested_symbols - self.failed_symbols

    @property
    def total_remote_files(self) -> int:
        return sum(len(entry.files) for entry in self.per_symbol if entry.error is None)


@dataclass(slots=True)
class SymbolListingError:
    symbol: str
    error: str


@dataclass(slots=True)
class DiffEntry:
    remote: ArchiveFile
    local_path: Path
    reason: Literal["new", "updated"]

    @property
    def url(self) -> str:
        return f"{S3_DOWNLOAD_PREFIX}/{self.remote.key}"


@dataclass(slots=True)
class DiffResult:
    to_download: list[DiffEntry]
    skipped: int
    total_remote: int
    listing_errors: list[SymbolListingError]

    @property
    def listing_failed_symbols(self) -> int:
        return len(self.listing_errors)


@dataclass(slots=True)
class DownloadResult:
    """Count ZIP and checksum objects separately. failed_paths contains exhausted retries."""

    total_remote: int
    skipped: int
    downloaded: int
    failed: int
    listing_errors: list[SymbolListingError]
    failed_paths: list[Path] = field(default_factory=list)

    @property
    def listing_failed_symbols(self) -> int:
        return len(self.listing_errors)


@dataclass(slots=True)
class VerifyDiffResult:
    to_verify: list[Path]
    skipped: int
    orphan_zips: list[Path]
    orphan_checksums: list[Path]

    @property
    def total_zips(self) -> int:
        """Include orphan ZIPs in the number of local ZIPs."""
        return len(self.to_verify) + self.skipped + len(self.orphan_zips)


@dataclass(slots=True)
class VerifyResult:
    """Counts local ZIPs. Failed paths and diagnostics survive deletion of a failed pair."""

    skipped: int
    verified: int
    orphan_zips: int
    orphan_checksums: int
    failed_details: dict[Path, str]

    @property
    def failed(self) -> int:
        return len(self.failed_details)

    @property
    def total_zips(self) -> int:
        """Include orphan ZIPs in the number of local ZIPs."""
        return self.skipped + self.verified + self.failed + self.orphan_zips
