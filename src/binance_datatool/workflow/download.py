from __future__ import annotations

import os
from collections import defaultdict
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from loguru import logger

from binance_datatool.archive import (
    ArchiveClient,
    DownloadRequest,
    SymbolArchiveDir,
    prepare_archive_downloader,
)

from .list_files import ArchiveListFilesWorkflow
from .results import DiffEntry, DiffResult, DownloadResult, SymbolListingError

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from binance_datatool.archive import Aria2DownloadResult
    from binance_datatool.common import DataFrequency, DataType, MarketType

    from .results import ListFilesResult


class ArchiveDownloadWorkflow:
    def __init__(
        self,
        market_type: MarketType,
        data_freq: DataFrequency,
        data_type: DataType,
        symbols: Sequence[str],
        archive_home: Path,
        interval: str | None = None,
        dry_run: bool = False,
        inherit_aria2_proxy: bool = False,
        progress_bar: bool = False,
        client: ArchiveClient | None = None,
        download_func: Callable[..., Aria2DownloadResult] | None = None,
        concurrency: int = 64,
        stdout_to_stderr: bool = False,
    ) -> None:
        """Require positive transfer concurrency.

        An injected download_func bypasses aria2 preparation. It receives the list of
        DownloadRequest objects as its first positional argument and inherit_proxy,
        concurrency and progress_bar as keyword arguments. stdout_to_stderr controls
        child output only for the built-in downloader.
        """
        if concurrency < 1:
            raise ValueError("concurrency must be at least 1")
        self.concurrency = concurrency
        self.market_type = market_type
        self.data_freq = data_freq
        self.data_type = data_type
        self.symbols = list(symbols)
        self.archive_home = archive_home
        self.interval = interval
        self.dry_run = dry_run
        self.inherit_aria2_proxy = inherit_aria2_proxy
        self.progress_bar = progress_bar
        self.client = client or ArchiveClient()
        self.download_func = download_func
        self.stdout_to_stderr = stdout_to_stderr

    def _build_diff_result(self, list_result: ListFilesResult) -> DiffResult:
        to_download: list[DiffEntry] = []
        skipped = 0
        listing_errors: list[SymbolListingError] = []
        names_by_dir: dict[str, set[str]] = defaultdict(set)
        remaining_by_dir: dict[str, int] = defaultdict(int)
        locations_by_key: dict[str, tuple[str, str]] = {}
        for entry in list_result.per_symbol:
            if entry.error is None:
                for remote_file in entry.files:
                    # Normalize separators and dots with Path without allocating a
                    # full local path for every object that will be skipped.
                    key = str(Path(remote_file.key))
                    parent, name = os.path.split(key)
                    parent = parent or "."
                    locations_by_key[remote_file.key] = (parent, name)
                    names_by_dir[parent].add(name)
                    remaining_by_dir[parent] += 1
        snapshots = {}

        for entry in list_result.per_symbol:
            if entry.error is not None:
                listing_errors.append(SymbolListingError(symbol=entry.symbol, error=entry.error))
                continue

            for remote_file in entry.files:
                parent, name = locations_by_key[remote_file.key]
                if parent not in snapshots:
                    snapshots[parent] = SymbolArchiveDir(
                        self.archive_home / parent
                    ).download_snapshot(names_by_dir[parent])
                snapshot = snapshots[parent]
                stat = snapshot.stat(name)
                remaining_by_dir[parent] -= 1
                if remaining_by_dir[parent] == 0:
                    del snapshots[parent]
                if (
                    stat is not None
                    and stat.st_size == remote_file.size
                    and not snapshot.control_exists(name)
                    and stat.st_mtime >= remote_file.last_modified.timestamp()
                ):
                    skipped += 1
                    continue

                reason: Literal["new", "updated"] = "updated" if stat is not None else "new"
                local_path = self.archive_home / remote_file.key
                to_download.append(
                    DiffEntry(remote=remote_file, local_path=local_path, reason=reason)
                )

        return DiffResult(
            to_download=to_download,
            skipped=skipped,
            total_remote=list_result.total_remote_files,
            listing_errors=listing_errors,
        )

    def _invalidate_verified_markers(self, entries: Sequence[DiffEntry]) -> None:
        targets_by_dir: dict[Path, set[str]] = defaultdict(set)
        for entry in entries:
            if entry.reason != "updated":
                continue

            path = entry.local_path
            if path.name.endswith(".CHECKSUM"):
                targets_by_dir[path.parent].add(path.name.removesuffix(".CHECKSUM"))
            elif path.name.endswith(".zip"):
                targets_by_dir[path.parent].add(path.name)

        for dir_path, zip_names in targets_by_dir.items():
            SymbolArchiveDir(dir_path).clear_markers_many(zip_names)

    @staticmethod
    def _delete_updated_files(entries: Sequence[DiffEntry]) -> None:
        """A stale file could otherwise pass the completeness check after a failed batch."""
        for entry in entries:
            if entry.reason == "updated":
                entry.local_path.unlink(missing_ok=True)

    async def run(self) -> DiffResult | DownloadResult:
        """Set dry_run=True for a read-only comparison of remote and local files.

        Before any transfer, a real run clears matching verification markers and deletes
        all local ZIPs and checksums scheduled for replacement. The workflow does not
        restore deleted files or markers if a transfer fails.

        A real run returns transfer counts and per-symbol listing errors.
        """
        list_workflow = ArchiveListFilesWorkflow(
            market_type=self.market_type,
            data_freq=self.data_freq,
            data_type=self.data_type,
            symbols=self.symbols,
            interval=self.interval,
            progress_bar=self.progress_bar,
            client=self.client,
        )
        list_result = await list_workflow.run()
        logger.info("scanning local store for diff")
        diff_result = self._build_diff_result(list_result)
        logger.info(
            "diff complete: {} up to date, {} to download",
            diff_result.skipped,
            len(diff_result.to_download),
        )

        if self.dry_run:
            return diff_result

        if not diff_result.to_download:
            return DownloadResult(
                total_remote=diff_result.total_remote,
                skipped=diff_result.skipped,
                downloaded=0,
                failed=0,
                listing_errors=diff_result.listing_errors,
            )

        download_func = self.download_func
        if download_func is None:
            download_func = prepare_archive_downloader(stdout_to_stderr=self.stdout_to_stderr)

        # Validate every destination before removing any existing files or markers.
        requests = [
            DownloadRequest(url=entry.url, local_path=entry.local_path)
            for entry in diff_result.to_download
        ]

        self.archive_home.mkdir(parents=True, exist_ok=True)
        self._invalidate_verified_markers(diff_result.to_download)
        self._delete_updated_files(diff_result.to_download)

        logger.info("downloading {} file(s)", len(requests))
        aria2_result = download_func(
            requests,
            inherit_proxy=self.inherit_aria2_proxy,
            concurrency=self.concurrency,
            progress_bar=self.progress_bar,
        )

        return DownloadResult(
            total_remote=diff_result.total_remote,
            skipped=diff_result.skipped,
            downloaded=aria2_result.succeeded,
            failed=len(aria2_result.failed_requests),
            failed_paths=[request.local_path for request in aria2_result.failed_requests],
            listing_errors=diff_result.listing_errors,
        )
