# Testing

Run `uv run pytest` for the offline suite. The [CI matrix](../.github/workflows/ci.yml)
defines the Python versions tested on pushes and pull requests. The
[release workflow](../.github/workflows/publish.yml) also uses offline tests.

## Fixtures and assertions

For listing and download workflow tests, configure `FakeArchiveClient` in
[conftest.py](../tests/conftest.py) with symbols, per-symbol files or exceptions.
It records the batch progress-bar setting. Use `sample_archive_files` for a ZIP/checksum
pair. For HTTP client tests, replace the session's responses so the real listing parser runs.

Use the smallest public interface that exposes a result, error, or file effect. Exercise
CLI help and option registration through invocation. With `CliRunner`, assert exact machine
records and stream routing. For diagnostics check the relevant symbol, path or error and its
destination. Check summary counts and filesystem effects through the workflow results.

## Verification interrupts

The [Linux SIGINT regressions](../tests/test_verify_interrupt.py) launch a real CLI and
spawned workers against disposable files. The harness waits for observable progress or a
controlled startup or submission point, drains both streams and sends one process-group
SIGINT. Check the persisted effects and that workers exit. The harness deadline bounds test
cleanup and makes no promise about product shutdown latency.

## Live checks

The [weekly workflow](../.github/workflows/integration.yml) runs `uv run pytest --run-integration`
and supports manual dispatch. It checks archive-wide symbol inference and compares current
symbols with exchangeInfo. Only the exchangeInfo comparison skips on HTTP 403 or 451,
including during the SDK's initial ping. Archive listing errors, unexpected inference
failures, metadata mismatches and other API errors fail the checks.
