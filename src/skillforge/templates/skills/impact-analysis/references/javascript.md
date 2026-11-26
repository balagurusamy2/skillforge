# JavaScript / TypeScript / Angular / React / Node tracing

## Precise dependents
```
python3 <skill>/scripts/depgraph.py js --root . --target <path/to/file.ts> --depth 4
```
Parses `import`/`export from`/`require`/`import()` in `.js .jsx .ts .tsx .mjs .cjs`, resolves relative paths, `index.*` files and `tsconfig.json` `baseUrl`/`paths` aliases (e.g. `@app/core`). **Angular:** it also links components through their `selector` used in other components' templates (`templateUrl` HTML or inline `template`).

## Links imports can miss
- Angular DI: services injected via `inject(X)` or constructor params are covered by imports; but check `providers:` arrays, `InjectionToken`s and `providedIn` scopes.
- Angular routing: `loadChildren`/`loadComponent` lazy routes, route `path:` strings, guards/resolvers.
- Angular templates: pipes (`| pipeName`), directives by attribute selector (`[appX]`), `@Input()`/`@Output()` names used in parent templates — `rg -n "<selector>|\[inputName\]|\(outputName\)" --glob '*.html'`
- NgRx/Redux: action type strings, selectors, effects listening to actions.
- React: context providers, prop names, lazy `React.lazy(() => import(...))`.
- Node/Express/Nest: route strings (`app.get("/x"`, `@Get('x')`), env vars (`process.env.X`), queue/topic names.
- Backend contracts: if the frontend calls a changed REST endpoint, grep the URL path in services (`rg -n "/api/parts"`).

## If tools are installed (optional, do not install)
`npx tsc --noEmit` after the change is the fastest whole-project type check; `madge --circular`; `ng build` for template errors.
