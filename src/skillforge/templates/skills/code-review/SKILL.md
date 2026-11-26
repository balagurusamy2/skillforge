---
name: code-review
description: Review a diff, branch or pull request for correctness, design, tests, performance and maintainability, and report findings ranked by severity. Use when asked to review code or a PR.
---
# Code review

## Steps
1. Get the diff (`git diff main...HEAD`, or the PR via GitHub MCP). Read the linked ticket for intent.
2. Check, in this order:
   - **Correctness:** logic errors, null handling, off-by-one, concurrency, transaction boundaries, error handling.
   - **Tests:** does each behaviour change have a test? Do tests assert outcomes, not implementation?
   - **Design:** layering, naming, duplication, API/backward compatibility.
   - **Performance:** N+1 queries, unbounded loops/collections, missing pagination or indexes.
   - **Operability:** logging, metrics, config, feature flags.
3. Run the `security-review` skill on anything touching auth, input parsing, SQL, files or secrets.

## Output
A table: severity (blocker / major / minor / nit), file:line, issue, suggested fix. End with a one-line verdict: approve / approve with changes / request changes. Do not edit files.
