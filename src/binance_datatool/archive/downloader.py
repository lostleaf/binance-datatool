from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING

from binance_datatool.common.progress import ProgressEvent, make_reporter

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

PROXY_ENV_VARS = (
    "http_proxy",
    "https_proxy",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "all_proxy",
    "ALL_PROXY",
    "no_proxy",
    "NO_PROXY",
)


class Aria2NotFoundError(FileNotFoundError):
    """Raised when ``aria2c`` is not available in ``PATH``."""


@dataclass(slots=True, frozen=True)
class DownloadRequest:
    """Save the download to local_path even when the URL has a different filename.

    Construction raises ValueError if the filename or parent path has leading or
    trailing whitespace or contains a carriage return or newline.
    """

    url: str
    local_path: Path

    def __post_init__(self) -> None:
        # aria2 trims each option and reads one per line. A changed path can overwrite
        # a different file even when the transfer reports success.
        for value in (self.local_path.name, str(self.local_path.parent)):
            if value != value.strip() or "\r" in value or "\n" in value:
                raise ValueError(f"Invalid whitespace in aria2 download path: {self.local_path!r}")


@dataclass(slots=True)
class Aria2DownloadResult:
    requested: int
    failed_requests: list[DownloadRequest]

    @property
    def succeeded(self) -> int:
        return self.requested - len(self.failed_requests)


def _find_aria2c() -> str:
    executable = shutil.which("aria2c")
    if executable is None:
        raise Aria2NotFoundError("aria2c executable not found in PATH.")
    return executable


def _chunk_requests(
    requests: Sequence[DownloadRequest],
    batch_size: int,
) -> list[list[DownloadRequest]]:
    return [list(requests[i : i + batch_size]) for i in range(0, len(requests), batch_size)]


def _build_env(*, inherit_proxy: bool) -> dict[str, str] | None:
    if inherit_proxy:
        return None

    env = os.environ.copy()
    for variable in PROXY_ENV_VARS:
        env.pop(variable, None)
    return env


def _write_input_file(requests: Sequence[DownloadRequest]) -> Path:
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        delete=False,
        prefix="archive_aria2_",
    ) as input_file:
        for request in requests:
            request.local_path.parent.mkdir(parents=True, exist_ok=True)
            input_file.write(f"{request.url}\n")
            input_file.write(f"  dir={request.local_path.parent}\n")
            input_file.write(f"  out={request.local_path.name}\n")
        return Path(input_file.name)


def _run_batch(
    executable: str,
    requests: Sequence[DownloadRequest],
    *,
    inherit_proxy: bool,
    concurrency: int,
    stdout_to_stderr: bool,
) -> int:
    input_file_path = _write_input_file(requests)
    try:
        cmd = [
            executable,
            "-i",
            str(input_file_path),
            f"-j{concurrency}",
            "-x4",
            "-q",
            "--allow-overwrite=true",
            "--auto-file-renaming=false",
        ]
        output_options = {"stdout": subprocess.PIPE, "text": True} if stdout_to_stderr else {}
        completed = subprocess.run(
            cmd,
            check=False,
            env=_build_env(inherit_proxy=inherit_proxy),
            **output_options,
        )
        if stdout_to_stderr:
            sys.stderr.write(completed.stdout)
    finally:
        input_file_path.unlink(missing_ok=True)

    return completed.returncode


def _is_download_complete(request: DownloadRequest) -> bool:
    if not request.local_path.exists():
        return False
    control_file = request.local_path.with_name(request.local_path.name + ".aria2")
    return not control_file.exists()


def _find_missing_requests(
    requests: Sequence[DownloadRequest],
) -> list[DownloadRequest]:
    return [r for r in requests if not _is_download_complete(r)]


def download_archive_files(
    requests: Sequence[DownloadRequest],
    *,
    inherit_proxy: bool,
    batch_size: int = 512,
    concurrency: int = 64,
    max_tries: int = 3,
    progress_bar: bool = False,
    stdout_to_stderr: bool = False,
) -> Aria2DownloadResult:
    """Download in batches of at most 512. A failed batch retries only incomplete objects.

    aria2 may overwrite an existing file at each request's local_path. It does not
    automatically rename downloads to avoid collisions.

    batch_size and concurrency must be positive. max_tries includes the first attempt.
    An empty request sequence needs no aria2. A nonempty one raises Aria2NotFoundError
    if aria2c is unavailable. Set stdout_to_stderr to forward child stdout after each batch.
    """
    return _download_archive_files(
        requests,
        inherit_proxy=inherit_proxy,
        batch_size=batch_size,
        concurrency=concurrency,
        max_tries=max_tries,
        progress_bar=progress_bar,
        stdout_to_stderr=stdout_to_stderr,
    )


def prepare_archive_downloader(
    *, stdout_to_stderr: bool = False
) -> Callable[..., Aria2DownloadResult]:
    """Resolve aria2c before modifying the archive, raising Aria2NotFoundError if unavailable.

    The returned download_archive_files-compatible callable reuses the executable path.
    stdout_to_stderr sets its default child-output routing.
    """
    return partial(
        _download_archive_files,
        executable=_find_aria2c(),
        stdout_to_stderr=stdout_to_stderr,
    )


def _download_archive_files(
    requests: Sequence[DownloadRequest],
    *,
    inherit_proxy: bool,
    batch_size: int = 512,
    concurrency: int = 64,
    max_tries: int = 3,
    progress_bar: bool = False,
    stdout_to_stderr: bool = False,
    executable: str | None = None,
) -> Aria2DownloadResult:
    if concurrency < 1:
        raise ValueError("concurrency must be at least 1")
    if batch_size < 1:
        raise ValueError("batch_size must be at least 1")
    batch_size = min(batch_size, 512)
    if not requests:
        return Aria2DownloadResult(requested=0, failed_requests=[])

    if executable is None:
        executable = _find_aria2c()
    pending: list[DownloadRequest] = list(requests)

    for attempt in range(1, max_tries + 1):
        description = "Download" if attempt == 1 else f"Download retry {attempt - 1}"
        still_missing: list[DownloadRequest] = []
        batches = _chunk_requests(pending, batch_size=batch_size)

        with make_reporter(
            progress_bar,
            total=len(pending),
            description=description,
            log_interval=1,
        ) as reporter:
            for batch_index, batch in enumerate(batches, start=1):
                batch_label = f"batch {batch_index}/{len(batches)}"
                returncode = _run_batch(
                    executable,
                    batch,
                    inherit_proxy=inherit_proxy,
                    concurrency=concurrency,
                    stdout_to_stderr=stdout_to_stderr,
                )

                if returncode == 0:
                    reporter.tick(ProgressEvent(name=batch_label, ok=True, count=len(batch)))
                    continue

                batch_missing = _find_missing_requests(batch)
                batch_ok_count = len(batch) - len(batch_missing)

                if batch_ok_count > 0:
                    reporter.tick(ProgressEvent(name=batch_label, ok=True, count=batch_ok_count))
                if batch_missing:
                    reporter.tick(
                        ProgressEvent(name=batch_label, ok=False, count=len(batch_missing))
                    )
                    still_missing.extend(batch_missing)

        if not still_missing:
            return Aria2DownloadResult(requested=len(requests), failed_requests=[])

        pending = still_missing

    return Aria2DownloadResult(
        requested=len(requests),
        failed_requests=pending,
    )
