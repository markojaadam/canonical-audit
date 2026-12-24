# Changelog

This project follows [Semantic Versioning](https://semver.org). Before 1.0, minor releases may break the API.

## 0.1.2 - 2026-12-24

- Package metadata: added links to the repository, issues and changelog. No code changes.

## 0.1.1 - 2026-12-22

- Fix `nfc` and `nfkc` returning a `str` subclass (such as a `StrEnum` member) unchanged on
  Python 3.11 to 3.13 when it was already normalized. They now return a plain `str`, so
  report keys no longer differ between Python versions.

## 0.1.0 - 2026-12-22

- Initial release: `audit()` collision report for any key function, ready-made string
  normalizers and `compose`, deterministic JSON output.
