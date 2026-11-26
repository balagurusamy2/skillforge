---
name: fastapi
description: Build or change Python web services with FastAPI and Pydantic v2, covering routers, request and response models, dependency injection, settings, error handling, async I/O and service layering. Use for any FastAPI endpoint or Python service code; use the sqlalchemy skill for DB models and queries.
---
# FastAPI services

Read first: `pyproject.toml` (Python version, FastAPI/Pydantic versions, tools), the app factory (`main.py`), one existing router + service + test. Match existing structure over this guide.

## Layout
```
src/app/
  main.py            # create_app(): routers, middleware, exception handlers
  config.py          # Settings (pydantic-settings)
  orders/            # one package per feature
    router.py        # HTTP only: parse, call service, map errors
    schemas.py       # Pydantic request/response models
    service.py       # business logic, no FastAPI imports
    repository.py    # DB access (see sqlalchemy skill)
```
Dependency direction: `router → service → repository`. Services don't import `fastapi`; that keeps them testable and reusable from workers/CLIs.

## Routers and schemas
```python
router = APIRouter(prefix="/orders", tags=["orders"])

class CreateOrder(BaseModel):
    reference: str = Field(min_length=1, max_length=40)
    quantity: PositiveInt

class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    reference: str
    status: OrderStatus

@router.post("", status_code=status.HTTP_201_CREATED, response_model=OrderOut)
async def create_order(body: CreateOrder, svc: OrderService = Depends(get_order_service)) -> OrderOut:
    return await svc.create(body)
```
- Always declare `response_model` (or a return type) so internal fields never leak.
- Separate input and output models; never return ORM objects without a schema.
- Status codes: 201 create, 204 delete, 404, 409 conflict, 422 validation (FastAPI default).
- List endpoints are paginated (`limit` capped, `offset` or cursor).

## Dependencies and settings
- `Depends` for DB sessions, services, current user. Build services in a provider function so tests can override with `app.dependency_overrides`.
- `class Settings(BaseSettings)` with env vars; one cached `get_settings()`. No secrets in code or default values.

## Errors
Domain exceptions (`OrderNotFound`) raised in services; one exception handler per type in `main.py` mapping to `HTTPException`-style JSON (`{"detail": ...}` or RFC 7807). Don't `raise HTTPException` inside services.

## Async rules
- `async def` endpoints must only await non-blocking I/O (async DB driver, `httpx.AsyncClient`). Blocking libraries → plain `def` endpoint (runs in threadpool) or `run_in_threadpool`.
- One shared `httpx.AsyncClient` with timeouts (created in lifespan), not one per request.
- Background work that must survive a crash goes to a queue (Celery/RQ/Arq), not `BackgroundTasks`.

## Security and observability
Auth via a `Depends(get_current_user)` dependency on every non-public router; check ownership in the service. Structured logging (`structlog` or `logging` with JSON), no PII; `/health` endpoint; request-id middleware.

## Tooling
`uv run ruff check --fix && uv run ruff format && uv run mypy src && uv run pytest -q`
