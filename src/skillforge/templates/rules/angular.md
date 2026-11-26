---
applyTo: **/*.ts,**/*.html,**/*.scss
---
# Angular / TypeScript rules
- Angular 17+: standalone components, OnPush, signals; built-in control flow (`@if`, `@for` with `track`).
- `strict` TypeScript; no `any` (use `unknown` + narrowing); typed models for every API response.
- Features don't import other features; shared code goes to `shared/` or `core/`.
- HTTP only in services; cross-cutting concerns (auth, errors) in interceptors.
- No manual `subscribe` without `takeUntilDestroyed()`; prefer `toSignal` / `async` pipe.
- Tests: TestBed + `HttpTestingController`; name tests after acceptance criteria IDs when a spec exists.
