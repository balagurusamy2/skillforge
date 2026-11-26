---
name: python-testing
description: Write or fix Python tests with pytest, fixtures, mocking, FastAPI TestClient/httpx, async tests, Testcontainers and import-linter architecture contracts. Use when adding tests, raising coverage, fixing flaky tests, or implementing a test-first task in Python.
---
# Python testing (pytest)

Match the repo's test layout (`tests/` mirroring `src/`), `conftest.py` fixtures and plugins first.

## Pick the cheapest test that proves the behaviour
| What | Test |
| --- | --- |
| Pure logic, services | plain pytest; fake repositories or `unittest.mock`/`pytest-mock` at boundaries |
| HTTP layer | `TestClient(app)` (sync) or `httpx.AsyncClient(transport=ASGITransport(app))` + `app.dependency_overrides` |
| DB queries and migrations | Testcontainers Postgres + `alembic upgrade head` in a session fixture |
| External HTTP APIs | `respx` (httpx) or `responses` (requests); never call real services |
| Architecture rules | import-linter contracts (generated from `.skillforge/architecture.json`) |

## Conventions
- Names trace to specs: `def test_ac1_2_rejects_duplicate_order():` (`spec-verify` reads this).
- Arrange / Act / Assert; one behaviour per test; plain `assert` with clear values.
- Fixtures for setup, function-scoped by default; factories (`factory_boy` or small builder functions) for data.
- `@pytest.mark.parametrize` for input tables instead of loops.
- Async: `pytest-asyncio` (or `anyio`) with the repo's configured mode; never `asyncio.run` inside tests.
- Time and randomness injected or frozen (`freezegun` / `time-machine`); no `sleep`.
- Mock where the name is **used** (`mocker.patch("app.orders.service.send_email")`), not where it's defined.

## FastAPI example
```python
@pytest.fixture
def client(fake_orders):
    app.dependency_overrides[get_order_service] = lambda: OrderService(fake_orders)
    yield TestClient(app)
    app.dependency_overrides.clear()

def test_ac1_2_rejects_duplicate_order(client):
    client.post("/orders", json={"reference": "A1", "quantity": 1})
    r = client.post("/orders", json={"reference": "A1", "quantity": 1})
    assert r.status_code == 409
```

## import-linter (architecture fitness)
```ini
[importlinter]
root_package = app
[importlinter:contract:layers]
name = Layers
type = layers
layers =
    app.api
    app.services
    app.repositories
```
Run with `lint-imports` in CI next to the tests.

## Run
`uv run pytest -q`, one test: `uv run pytest -q tests/orders/test_service.py::test_ac1_2_rejects_duplicate_order`, coverage: `uv run pytest --cov=src --cov-report=term-missing`.
