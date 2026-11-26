---
name: spring-data-jpa
description: Design or change JPA/Hibernate entities, Spring Data repositories, queries, transactions and DB migrations (Flyway/Liquibase), avoiding N+1 queries, lazy-loading traps and unsafe schema changes. Use whenever entities, repositories, queries or database schema are added, changed or reviewed.
---
# Spring Data JPA (ORM)

First read: an existing entity and repository, the migration tool and folder (`db/migration` for Flyway, `db/changelog` for Liquibase), and `spring.jpa.*` settings. Follow existing naming.

## Entities
```java
@Entity
@Table(name = "orders")
class Order {
    @Id @GeneratedValue(strategy = GenerationType.SEQUENCE) Long id;
    @Column(nullable = false, length = 40) String reference;
    @Enumerated(EnumType.STRING) OrderStatus status;     // never ORDINAL
    @ManyToOne(fetch = FetchType.LAZY, optional = false) Customer customer;
    @OneToMany(mappedBy = "order", cascade = CascadeType.ALL, orphanRemoval = true)
    List<OrderLine> lines = new ArrayList<>();
    @Version Long version;                               // optimistic locking for concurrent edits
    protected Order() {}                                 // for JPA
}
```
- All `@ManyToOne` / `@OneToOne` are `LAZY` (the defaults are EAGER). Collections stay LAZY.
- `equals/hashCode` on the id (null-safe) or a natural key, never on all fields or collections. No Lombok `@Data` on entities.
- Entities are not DTOs: never serialise them in REST responses.
- `spring.jpa.open-in-view=false`; `ddl-auto` is `validate` (or `none`) outside local dev.

## Repositories and queries
- Derived queries for simple cases; `@Query` (JPQL) for anything with joins; native SQL only with a reason in the plan.
- **N+1:** when a use case reads a collection or association, fetch it in the same query: `@EntityGraph(attributePaths = "lines")` or `join fetch`. Check the SQL log (`spring.jpa.show-sql` in tests or `hibernate.generate_statistics`).
- Read-only views: return interface/record projections instead of entities.
- Paging: `Page<T> findBy...(Pageable)`; for large exports use `Stream<T>` in a read-only transaction or keyset pagination.
- Never build JPQL/SQL by string concatenation with user input. Use parameters or the Criteria API / Specifications.
- Bulk updates: `@Modifying @Query("update ...")` plus `clearAutomatically = true`, or `saveAll` in batches with `hibernate.jdbc.batch_size`.

## Transactions
- Service-level `@Transactional`; reads `readOnly = true`. Lazy loading outside a transaction is a bug, so fix the query, don't widen the transaction.
- Handle `OptimisticLockingFailureException` as 409 Conflict.

## Schema changes (Flyway/Liquibase)
- Every schema change is a new migration file (`V{n}__description.sql`), never an edit of an applied one.
- **Expand → migrate → contract** for anything existing code or other services read:
  1. add nullable column / new table (deploy)
  2. backfill + dual-write (deploy)
  3. make NOT NULL / drop old column in a later release
- Add indexes for new foreign keys and for columns in new `WHERE`/`ORDER BY` clauses; use `CREATE INDEX CONCURRENTLY` on PostgreSQL for big tables.
- Check `impact-analysis` → `non-code-links.md` for views, stored procedures, reports or ETL reading the same tables.

## Tests
`@DataJpaTest` with Testcontainers (real DB engine, not H2 when production is PostgreSQL/Oracle). Assert the number of SQL statements for list queries to catch N+1.
