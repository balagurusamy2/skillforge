---
name: spring-boot
description: Build or change Spring Boot 3.x/4.x code, including REST controllers, services, configuration, validation, error handling, security wiring and observability, following the team's layering rules. Use for any Spring Boot application code that isn't JPA mapping or tests (those have their own skills).
---
# Spring Boot

Read the repo first: Boot and Java version (`pom.xml` / `build.gradle`), package style (layered or by feature), and an existing controller/service pair to copy conventions from. **Match the existing code** over this guide when they differ, and mention the difference.

## Structure
- Package by feature when the repo does (`order/OrderController`, `order/OrderService`, `order/OrderRepository`); otherwise follow the existing layers.
- Dependency direction: `controller → service → repository`. Controllers hold no business logic or repository calls. Services never return entities to controllers.
- Constructor injection only (`final` fields, single constructor, no `@Autowired` on fields).

## REST controllers
```java
@RestController
@RequestMapping("/api/orders")
class OrderController {
    private final OrderService orders;
    OrderController(OrderService orders) { this.orders = orders; }

    @PostMapping
    ResponseEntity<OrderResponse> create(@Valid @RequestBody CreateOrderRequest req) {
        OrderResponse created = orders.create(req);
        return ResponseEntity.created(URI.create("/api/orders/" + created.id())).body(created);
    }

    @GetMapping("/{id}")
    OrderResponse get(@PathVariable long id) { return orders.get(id); }
}
```
- DTOs are `record`s with Jakarta validation (`@NotBlank`, `@Positive`, `@Size`). Map entity ↔ DTO in the service or a mapper class.
- Status codes: 201 + `Location` for create, 204 for delete, 404 for not found, 409 for conflicts, 422/400 for validation.
- Paginate list endpoints (`Pageable`, max page size), never return unbounded lists.

## Errors
One `@RestControllerAdvice` returning RFC 7807 `ProblemDetail`:
```java
@ExceptionHandler(OrderNotFoundException.class)
ProblemDetail notFound(OrderNotFoundException e) {
    return ProblemDetail.forStatusAndDetail(HttpStatus.NOT_FOUND, e.getMessage());
}
```
Domain exceptions are unchecked and specific (`OrderNotFoundException`), never `RuntimeException("...")`. Don't leak stack traces or SQL in responses.

## Configuration
- Typed config with `@ConfigurationProperties` records plus `@Validated`, not scattered `@Value`.
- Secrets from environment/vault, never in `application.yml`. Profile files for env differences only.

## Transactions and services
- `@Transactional` on service methods that write; `@Transactional(readOnly = true)` for reads. Never on controllers.
- No remote calls (HTTP, Kafka send) inside a DB transaction unless the plan says so; use the outbox pattern or `@TransactionalEventListener(phase = AFTER_COMMIT)`.

## HTTP clients and messaging
- `RestClient` (or `WebClient` in reactive apps) with timeouts set; wrap calls behind an interface for testing. Add retries only for idempotent calls.
- Kafka listeners must be idempotent (dedupe key) and set an error handler with a dead-letter topic.

## Security
Every new endpoint gets an explicit rule in the `SecurityFilterChain` or `@PreAuthorize`. Check object ownership in the service (IDOR), not only roles.

## Observability
SLF4J with placeholders (`log.info("Order {} created", id)`), no PII. Expose health via Actuator; add a `@Timed` or Micrometer counter for new business flows.

## Done when
Build green, new code covered by tests (see `java-testing`), and no new layering violations (`architecture-fit` → `fitness.py`).
