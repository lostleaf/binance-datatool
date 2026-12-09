# AGENTS.md

## Project boundaries

- This package manages historical archive discovery, downloading, local storage, and SHA256
  verification. Checked-in source, tests, and configuration establish current behavior when
  documentation conflicts with them.
- Use English for documentation, comments, docstrings, logs, CLI text, and developer-facing text.
  Keep Python code compatible with Python 3.11.
- Keep `temp/` materials outside the public package surface and project documentation.
- Update the relevant documentation when behavior, public interfaces, or contributor workflows
  change.
- Use Conventional Commits. Keep issue numbers out of commit subjects and retain the pull request
  number GitHub adds to squash merges. Use a closing reference in the commit body when the change
  fixes a public issue.

## Task guidance

- Before changing layer dependencies, Python interfaces, historical symbol inference or
  transfer and verification outcomes, read [architecture](docs/architecture.md).
- For listing requests, proxy settings, storage paths or verification markers, read the
  [archive protocol](docs/archive-protocol.md).
- Before changing tests, fixtures or CI checks, read the [testing guide](docs/testing.md).
- When a release changes a caller's commands, imports, result fields or stored data, update
  the [migration notes](docs/migration.md).
