---
name: sqlalchemy
description: Design or change SQLAlchemy 2.0 ORM models, sessions, queries and transactions, plus Alembic migrations. Avoids N+1 queries, session-scope bugs and unsafe schema changes. Use whenever Python DB models, queries or migrations are added, changed or reviewed (also Django ORM, see the end).
---
# SQLAlchemy 2.0 (ORM) + Alembic

Read first: the `Base`/models module, how sessions are created (sync or async), `alembic/` config and the latest migration. Follow existing naming.

## Models (2.0 typed style)
```python
class Base(DeclarativeBase):
    pass

class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(String(40), unique=True)
    status: Mapped[OrderStatus] = mapped_column(Enum(OrderStatus, native_enum=False))
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), index=True)
    customer: Mapped["Customer"] = relationship(back_populates="orders")
    lines: Mapped[list["OrderLine"]] = relationship(back_populates="order", cascade="all, delete-orphan")
```
- Use `Mapped[...]` + `mapped_column`, not legacy `Column` style, when the repo is on 2.x.
- Index every foreign key and every column used in new filters/sorts.

## Sessions and transactions
- One session per request/unit of work, created by a dependency (`Depends(get_session)`), closed at the end. Never a global session.
- `with session.begin():` (or `async with session.begin():`) around writes; services don't call `commit()` in loops.
- Async apps: `AsyncSession` + async driver (`asyncpg`), `expire_on_commit=False`; never touch lazy relationships after the session closes.

## Queries
- 2.0 style: `session.execute(select(Order).where(Order.reference == ref)).scalar_one_or_none()`.
- **N+1:** load relationships the use case needs in the same query: `options(selectinload(Order.lines))` for collections, `joinedload(Order.customer)` for many-to-one. In async code lazy loading raises, so this is mandatory. Consider `lazy="raise"` on relationships to catch misses in tests.
- Never format SQL strings with user input; use bound parameters (`text("... where id = :id")`).
- Pagination with `limit/offset` (capped) or keyset for large tables; bulk work with `insert(...).values([...])` / `update(...)` statements.

## Alembic migrations
- One migration per schema change: `alembic revision --autogenerate -m "add order status"`, then **read and fix** the generated file (autogenerate misses renames, enum changes, server defaults, data moves).
- Expand → migrate → contract for columns other code or services read: add nullable → backfill → make NOT NULL / drop in a later release.
- Never edit an applied migration; keep `downgrade()` working or state why not.
- Check `impact-analysis` → `non-code-links.md` for views, reports, ETL or other services on the same tables.

## Tests
Real database engine via Testcontainers (`testcontainers[postgres]`) or a disposable DB; run migrations in the test setup (`alembic upgrade head`) so migrations are tested too. Each test in a transaction that is rolled back, or a fresh schema per session.

## Django ORM (if the repo uses Django)
Same rules: `select_related` (FK) / `prefetch_related` (collections) against N+1, `transaction.atomic()` for writes, one migration per change via `makemigrations` then review, `F()` / `update()` for bulk updates.
