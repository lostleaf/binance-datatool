# Migration notes

## Unreleased

### Direct download filenames

Direct Python downloads now use the filename in `DownloadRequest.local_path` even when it
differs from the URL basename. Existing files are not renamed. If earlier downloads
used the URL basename, check for those files before downloading again.

Constructing a [DownloadRequest](../src/binance_datatool/archive/downloader.py) raises
`ValueError` for whitespace that could change the destination in aria2's input file.

### Verification markers

Only [timestamped markers](archive-protocol.md#verification-markers) with ASCII digits
now count for verification and cleanup. Untimestamped names such as
`BTCUSDT-1m-2025-01-01.zip.verified` already could not skip hashing. Python's `int()`
previously accepted timestamps such as `+1000`, `1_000` and `１０００`. If no other fresh
valid marker exists, Datatool will verify those pairs again.

There is no archive-wide cleanup. Obsolete files stay on disk, even after verification
or a download update. Use `verify --dry-run` to preview pending ZIPs. Only a successful
SHA256 comparison during a real `verify` writes a fresh marker.

## 0.4.0

### Market type alias

0.4.0 removes the `TradeType` alias. Import `MarketType` from `binance_datatool.common`
or `binance_datatool.common.enums`.

The public Python keyword changed from `trade_type=` to `market_type=` in
[0.3.0](#market-type).

## 0.3.0

### Market type

0.3.0 introduced `MarketType`. In that release, `TradeType` resolved to the same
enum and emitted a `DeprecationWarning`.

Update public Python calls from `trade_type=` to `market_type=` when upgrading to 0.3.0.
The old keyword raises `TypeError` even when callers use the deprecated enum import.

Existing CLI command lines continue to work with the same positional values
(`spot`, `um`, and `cm`). Command help labels the argument `MARKET_TYPE`.

### Verification dry-run

For `verify --dry-run`, the terminal summary now says `already verified` where it used to say
`up to date`. Update JSON consumers of this mode to read `summary.already_verified` in place of
`summary.skipped`. The count represents ZIPs skipped because they have current verification
markers.

### Inference failures

Update Python callers of `ListSymbolsResult` and scripts that read `list-symbols --json`.

| Interface | Previous name | New name |
|-----------|---------------|----------|
| Python `ListSymbolsResult` | `unmatched` | `inference_failures` |
| Python `ListSymbolsResult` | `inference_failed_symbols` | `inference_failure_count` |
| `list-symbols` JSON | `uninferable` | `inference_failures` |
| `list-symbols` JSON | `summary.uninferable_symbols` | `summary.inference_failure_count` |

The list contains raw symbol names whose metadata inference failed. The count equals the
length of that list. Symbols with inferred metadata that the filter excludes still belong
to `filtered_out`. If you are upgrading from a version that exposed the older
`unmatched_symbols` count, switch directly to `inference_failure_count`.
