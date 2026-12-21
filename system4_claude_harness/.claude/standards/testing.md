# Testing Standards

- Keep unit tests deterministic and self-contained using `tmp_path` for file and SQLite artifacts.
- Every system must pass its automated `pytest` suite with zero skips or failures.