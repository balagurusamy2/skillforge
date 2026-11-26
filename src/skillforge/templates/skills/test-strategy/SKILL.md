---
name: test-strategy
description: Design a test plan for a feature or service covering the test pyramid, concrete test cases, test data and CI gates. Use when planning tests, raising coverage, or before a release.
---
# Test strategy

## Steps
1. List the behaviours to protect (from acceptance criteria and risk areas).
2. Map each to the cheapest test level that proves it: unit → slice/component → integration (Testcontainers) → contract (Pact/Spring Cloud Contract) → E2E (Playwright MCP for UI).
3. Write a test-case table: ID, level, scenario, data, expected result.
4. Cover the edges: nulls/empties, boundaries, concurrency, retries/timeouts, authz failures.
5. Define CI gates: coverage threshold on changed lines, mutation testing (PIT / mutmut) for core logic, flaky-test quarantine.

## Output
`docs/testing/<feature>-test-plan.md`, then generate the unit tests if asked.
