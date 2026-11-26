---
name: java-testing
description: Write or fix Java/Spring Boot tests with JUnit 5, AssertJ, Mockito, Spring test slices (WebMvcTest, DataJpaTest), Testcontainers, contract and architecture tests. Use when adding tests, raising coverage, fixing flaky tests, or implementing a test-first task.
---
# Java testing

Match the repo's existing test style and libraries first (look at 2–3 tests next to the code you change).

## Pick the cheapest test that proves the behaviour
| What | Test | Notes |
| --- | --- | --- |
| Domain/service logic | plain JUnit 5 + Mockito | no Spring context; fast |
| Controller mapping, validation, status codes, JSON | `@WebMvcTest(OrderController.class)` + `MockMvc` | mock the service with `@MockitoBean` |
| Repository queries, mappings, migrations | `@DataJpaTest` + Testcontainers | same DB engine as production |
| Full flow across layers | `@SpringBootTest(webEnvironment = RANDOM_PORT)` + Testcontainers | few of these |
| Other services' APIs | WireMock or Spring Cloud Contract | never call real external systems |
| Architecture rules | ArchUnit (generated from `.skillforge/architecture.json`) | runs in the normal build |

## Conventions
- Name and trace: `@DisplayName("AC-1.2 rejects duplicate order within 5 minutes")` when a spec exists (`spec-verify` reads this).
- Arrange / Act / Assert blocks; one behaviour per test; AssertJ (`assertThat(x).isEqualTo(...)`), not JUnit `assertEquals`.
- Test data via small builders or factory methods, not shared mutable fixtures.
- No `Thread.sleep`: use Awaitility for async; inject a `Clock` for time.
- `@Transactional` on tests hides lazy-loading and commit bugs: don't use it on integration tests that should prove commit behaviour.

## Testcontainers
```java
@Testcontainers
@DataJpaTest
@AutoConfigureTestDatabase(replace = AutoConfigureTestDatabase.Replace.NONE)
class OrderRepositoryTest {
    @Container @ServiceConnection
    static PostgreSQLContainer<?> db = new PostgreSQLContainer<>("postgres:16-alpine");
}
```
Reuse containers across test classes via a shared base or `@ImportTestcontainers` to keep the suite fast.

## Architecture test (ArchUnit)
```java
@AnalyzeClasses(packages = "com.acme")
class ArchitectureTest {
    @ArchTest static final ArchRule layers = layeredArchitecture().consideringOnlyDependenciesInLayers()
        .layer("api").definedBy("..controller..")
        .layer("service").definedBy("..service..")
        .layer("persistence").definedBy("..repository..")
        .whereLayer("api").mayNotBeAccessedByAnyLayer()
        .whereLayer("service").mayOnlyBeAccessedByLayers("api")
        .whereLayer("persistence").mayOnlyBeAccessedByLayers("service");
    @ArchTest static final ArchRule noCycles = slices().matching("com.acme.(*)..").should().beFreeOfCycles();
}
```

## Flaky tests
Find the shared state (static fields, DB rows, time, ordering), fix it; don't add retries. Quarantine only with a ticket.

## Run
`./gradlew test` or `mvn -q verify`; for one class `-Dtest=OrderServiceTest` / `--tests OrderServiceTest`.
