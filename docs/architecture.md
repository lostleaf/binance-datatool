# Architecture

## Python interfaces

| Import from | Use for |
|-------------|---------|
| [`binance_datatool.common`](../src/binance_datatool/common/__init__.py) | Market and dataset types, symbol inference, filters and Archive home resolution. Call a filter with a sequence to get matching records in input order. |
| [`binance_datatool.archive`](../src/binance_datatool/archive/__init__.py) | Async S3 listings, aria2 downloads, local symbol directories and SHA256 comparison. The module-level `list_symbols()` uses the default client. |
| [`binance_datatool.workflow`](../src/binance_datatool/workflow/__init__.py) | List symbols or files, plan and execute downloads, or verify local ZIPs. Await the listing and download workflows. Verification is synchronous. |

For session ownership and empty or failed batch listings, consult the methods on
[ArchiveClient](../src/binance_datatool/archive/client.py).

Before verifying files in a script, see
[`ArchiveVerifyWorkflow.run()`](../src/binance_datatool/workflow/verify.py)
for worker startup requirements and file cleanup options.

The root package exports version metadata. For helpers outside the package re-exports,
use their defining modules under `binance_datatool`.

- `common.path` provides `archive_path_parts`, `validate_interval` and `ARCHIVE_HOME_ENV_VAR`.
- `common.progress` provides `ProgressEvent` and `make_reporter`.
- `common.constants` provides `QUOTE_BASE_EXCLUDES`.
- `archive.symbol_dir` provides `collect_markers_by_zip`.

## Package boundaries

The CLI owns Typer registration, input normalization, stream routing and exit status. It
delegates to workflows that coordinate archive operations and return typed results. Archive
code owns remote listing, transfer and local filesystem operations. Between layers, imports
point only inward along CLI → Workflow → Archive → Common. A layer may use any lower layer
directly.

For changes to historical symbol classification, read the
[offline inference decision](adr/0001-infer-historical-symbols.md).
For scripts consuming command results, use the
[text formats](../skills/binance-datatool/SKILL.md#text-output) and
[JSON fields and exit codes](../skills/binance-datatool/references/json-results.md).

## Download and verification outcomes

| Outcome | Unit | Evidence |
|---------|------|----------|
| **Up to date** | One remote object, either ZIP or checksum | The local size matches the listing, its mtime is at least the remote last-modified time, and there is no accompanying `.aria2` control file. Download skips the transfer. |
| **Downloaded** | One remote object | The transfer succeeded in this run, including per-file retries. After a failed aria2 batch, only absent objects and those with a control file are retried. |
| **Verified** | One local ZIP | The SHA256 digest matched the sibling checksum in this run. A later run can count that ZIP as skipped using a [verification marker](archive-protocol.md#verification-markers). |

Download dry-runs list remote objects and return a read-only plan. A real, nonempty built-in
plan resolves aria2 before changing the Archive home. The workflow constructs every
[DownloadRequest](../src/binance_datatool/archive/downloader.py) to validate all destinations
before cleanup. For updated ZIPs and checksums, the workflow clears matching
[verification markers](archive-protocol.md#verification-markers) and removes
the outdated objects before transfer. Otherwise an old file could look complete after a
failed batch. Missing aria2 raises `Aria2NotFoundError` with the local archive intact. An
empty plan or injected downloader needs no aria2.

Verification scans only local symbol directories. A dry-run lists pending ZIPs without
hashing or cleanup. For the on-disk effects of a real run and recovery after Ctrl-C, see
[verification markers](archive-protocol.md#verification-markers).
