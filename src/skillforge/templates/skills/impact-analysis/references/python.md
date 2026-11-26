# Python tracing

## Precise dependents
```
python3 <skill>/scripts/depgraph.py python --root . --target <dotted.module or path.py> --depth 4
```
Uses the standard `ast` module to build the import graph (absolute and relative imports, `src/` layouts). It is module-level; for a function, grep its name inside the depth-1 modules: `rg -n "\b<func>\("`.

## Links imports can miss
- Dynamic imports: `importlib.import_module`, `__import__`, plugin entry points in `pyproject.toml` / `setup.cfg`
- Django: `INSTALLED_APPS`, `urls.py` (`path(`), signals (`@receiver`), string model refs (`"app.Model"`), migrations touching the same tables, templates (`{% include %}`, `{{ obj.field }}`)
- Flask / FastAPI: route decorators (`@app.get`, `@router.post`, `@bp.route`), dependency injection (`Depends(`)
- Celery / schedulers: `@shared_task`, `@app.task`, beat schedules referencing task names as strings
- SQLAlchemy: `__tablename__`, raw `text("...")` SQL, Alembic migrations
- Monkeypatching / `getattr(obj, "name")` — list as "not traceable"

## If tools are installed (optional, do not install)
`pydeps`, `pyright --outputjson` (find references), `import-linter` contracts.
