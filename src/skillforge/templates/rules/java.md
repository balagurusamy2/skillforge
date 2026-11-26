---
applyTo: **/*.java
---
# Java rules
- Java 21, Spring Boot 3. Constructor injection only; no field `@Autowired`.
- Layers: `controller` -> `service` -> `repository`. Controllers hold no business logic.
- DTOs as `record`s; map with MapStruct or explicit mappers, never expose JPA entities over HTTP.
- Validate input with Jakarta Bean Validation; return RFC 7807 problem details for errors.
- `Optional` for absent return values, never for fields or parameters.
- Tests: JUnit 5 + AssertJ + Mockito; Testcontainers for DB/Kafka integration tests. Test names `should_<result>_when_<condition>`.
- Logging: SLF4J with placeholders; never log PII or tokens.
