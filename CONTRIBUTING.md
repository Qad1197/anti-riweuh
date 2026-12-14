# Contributing to Agent Hygiene

Contributions are welcome! Please keep the project lightweight and true to its core principles:

1. **Zero external dependencies:** `scripts/scan.py` and `tests/test_scan.py` must use only the Python 3.8+ standard library.
2. **Read-only scanner:** `scripts/scan.py` must never write, modify, or delete any user files.
3. **Secret safety:** Never log or return raw API keys, tokens, cookies, or authorization headers.
4. **Tests required:** Add or update unit tests in `tests/test_scan.py` and verify `python -m unittest discover -s tests -v` passes before opening a pull request.
