# Binance archive protocol

## Listing and downloading

List a prefix with an HTTP GET to
`https://s3-ap-northeast-1.amazonaws.com/data.binance.vision`, passing `delimiter=/` and
`prefix` as query parameters. In the XML `ListBucketResult`, `CommonPrefixes/Prefix`
identifies child directories. Each `Contents` supplies the object key, size in bytes and
UTC last-modified time. Download objects from `https://data.binance.vision/{key}`.

When `IsTruncated` is true, request the next page with `marker=NextMarker`. If the response
omits a usable marker, directory listings use the last child prefix, then the last object
key. File listings use the last object key. With no marker source the listing ends.
Both namespaced and unqualified XML are accepted. HTTP client errors and request timeouts
are retried up to five attempts with exponential backoff.

Listings honor the environment's proxy configuration by default (`ArchiveClient.trust_env`).
For bulk transfers the download workflow strips HTTP, HTTPS, ALL and NO proxy variables
in both cases from the aria2 environment. The download default was chosen to avoid proxy-related
transfer problems. Pass `--aria2-proxy` or `inherit_aria2_proxy=True` when transfers need
the configured proxy. [Download proxy change](https://github.com/lostleaf/binance-datatool/commit/24b0d8f987d6f41078707c6c6899872354a578b3)

## Archive layout

Remote object keys are also paths relative to the local Archive home.

```text
data/{market path}/{frequency}/{dataset}/{symbol}/[{interval}/]{filename}
```

The market paths are `spot`, `futures/um` and `futures/cm`. Frequency is `daily` or
`monthly`. Kline-class datasets require an interval between symbol and filename. Other
datasets omit that layer. Check the [dataset matrix and intervals](../skills/binance-datatool/references/archive-availability.md)
for published combinations.

For kline archives the filename is `{symbol}-{interval}-{date}.zip`. Other datasets use
`{symbol}-{dataset}-{date}.zip`. Dates have the form `YYYY-MM-DD` for daily partitions
and `YYYY-MM` for monthly ones. For example, `data/spot/monthly/klines/BTCUSDT/1d/BTCUSDT-1d-2024-01.zip`
contains one month of daily candles. The sibling `.zip.CHECKSUM` normally contains
`{SHA256}  {filename}`. Datatool reads the first whitespace-delimited token as a
64-character hexadecimal digest and compares it verbatim with the computed lowercase
digest. An otherwise matching token containing uppercase A–F fails verification and
triggers the usual [failure cleanup](#verification-markers).

Spot and USDⓈ-M perpetual names concatenate base and quote. USDⓈ-M delivery names add
`_YYMMDD`. COIN-M contract names use `{BASE}USD_PERP` or `{BASE}USD_{YYMMDD}`.
Some bases begin with digits, such as `1000BONK` and `0G`. Historical names can end in
repeated `SETTLED` suffixes, optionally preceded by an underscore and followed by digits.
Keep the exact listed name in archive paths. See the
[COIN-M price kline exceptions](../skills/binance-datatool/references/archive-availability.md#coin-m-price-kline-symbols)
for datasets that use a bare pair.

## Verification markers

Datatool recognizes only `{zip_name}.{timestamp}.verified`, for example
`BTCUSDT-1m-2025-01-01.zip.001234.verified`. The full ZIP basename matches literally,
including dots and glob characters. The timestamp is a decimal integer written with one
or more ASCII digits (`[0-9]+`). Zero and leading zeros are valid.

Verification, `collect_markers_by_zip`, `clear_markers`, `clear_markers_many` and download
invalidation all use this rule, regardless of the number of targets. They ignore
untimestamped and malformed names and leave them on disk. See the
[migration notes](migration.md#unreleased) for the effect on existing archives.

For a paired ZIP and checksum, verification skips SHA256 when the greatest matching
timestamp is at least `ceil(max(zip_mtime, checksum_mtime))` in seconds. If either file's
contents change while both mtimes stay the same, a fresh marker still skips the hash
check. With no fresh marker, a real verify hashes the pair.

A real verify keeps orphan ZIPs, deletes orphan checksums, and clears their matched
markers. For each completed hash, the parent clears discovered markers. On success it
touches a marker dated with the later of the current whole second and the rounded-up source
mtime. On failure it writes no marker and deletes the pair unless `--keep-failed` is set. It reports
progress after applying these effects.

After an interrupt, rerun the same verification. The next run can reuse fresh markers.
It rehashes a pair if the worker finished hashing but the parent had yet to save its
marker, including interruptions between cleanup and marker creation. Ctrl-C can wait
for running or prefetched work to finish.
