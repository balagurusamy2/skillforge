---
applyTo: **/*.py
---
# Python rules
- Python 3.12, managed with `uv` (`uv add`, `uv run`). No bare `pip install`.
- Type hints everywhere; `ruff` for lint+format, `mypy --strict` on `src/`.
- FastAPI + Pydantic v2 for services; settings via `pydantic-settings`, never hard-coded.
- Tests: `pytest`, fixtures over setup methods, `pytest-asyncio` for async code.
- Prefer pure functions and small modules; no logic in `__init__.py`.
- Logging via `logging`/`structlog`; never print secrets or PII.
