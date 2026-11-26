---
name: angular
description: Build or change Angular (v17+) front-end code, including standalone components, signals, routing, services and HttpClient, forms, state, and unit tests. Use for any Angular component, service, route or template work.
---
# Angular

Read first: `angular.json`, `package.json` (Angular version), `tsconfig` path aliases, and one existing feature (component + service + spec). Follow the existing style (standalone vs NgModules, signals vs RxJS-heavy, NgRx or not).

## Structure
```
src/app/
  core/        # singletons: auth, http interceptors, guards, app-wide services
  shared/      # reusable dumb components, pipes, directives (no services with state)
  features/
    orders/    # routes, smart components, feature services, models
```
Features don't import from other features; shared code moves to `shared/` or `core/`.

## Components
- Standalone components, `changeDetection: ChangeDetectionStrategy.OnPush`.
- Signals for local state (`signal`, `computed`), `input()` / `output()` functions on v17.1+, else `@Input`/`@Output`.
- Built-in control flow (`@if`, `@for (x of xs; track x.id)`) instead of `*ngIf` / `*ngFor` on v17+.
- Smart (route) components fetch data via services; presentational components only take inputs and emit outputs.
- No business logic or HTTP calls in templates; no function calls in templates that do work (use `computed`).

## Services and HTTP
```ts
@Injectable({ providedIn: 'root' })
export class OrderService {
  private http = inject(HttpClient);
  getOrder(id: number) { return this.http.get<Order>(`/api/orders/${id}`); }
}
```
- Typed models for every API response; keep them in the feature's `models.ts`, matching the backend contract in the plan.
- Auth headers, error mapping and retries in interceptors (`withInterceptors`), not in each call.
- Unsubscribe automatically: `toSignal`, `async` pipe, or `takeUntilDestroyed()`.

## Routing and forms
- Lazy-load features: `loadComponent` / `loadChildren`; guards as functions (`CanActivateFn`).
- Typed reactive forms (`FormGroup<{...}>`, `nonNullable`) with validators mirroring backend validation.

## State
Signals + services for feature state; NgRx only if the repo already uses it, and then actions, reducers, effects and selectors per feature.

## Tests
- Component tests with `TestBed` (or the repo's Jest/Vitest setup) and Angular Testing Library style queries; HTTP with `provideHttpClientTesting()` + `HttpTestingController`.
- Test names trace to specs: `it('AC-1.2 shows error when order is a duplicate', ...)`.
- E2E for critical flows with Playwright (Playwright MCP is configured).

## Checks
`npx ng lint`, `npx ng test --watch=false`, `npx ng build`; architecture boundaries with dependency-cruiser (generated from `.skillforge/architecture.json`).
