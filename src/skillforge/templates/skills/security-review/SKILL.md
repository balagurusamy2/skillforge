---
name: security-review
description: Check code or a design against OWASP Top 10 and the team's secure-coding rules, including secrets, dependencies and authz. Use for any change touching authentication, input handling, data access, files or third-party libraries.
---
# Security review

## Checklist
- Injection: parameterised queries only; no string-built SQL/JPQL/shell.
- AuthN/AuthZ: every endpoint has an explicit access rule; object-level checks (IDOR).
- Input validation and output encoding; file upload type/size limits; path traversal.
- Secrets: none in code, config, tests or logs; loaded from vault/env.
- Crypto: no custom crypto; TLS everywhere; strong hashing for passwords (bcrypt/argon2).
- Dependencies: run `./gradlew dependencyCheckAnalyze` / `mvn org.owasp:dependency-check-maven:check` / `uv run pip-audit`; flag CVEs ≥ 7.0.
- Logging: no PII/tokens; security events are audited.
- AI-specific: no untrusted text passed to prompts/tools without guarding against prompt injection.

## Output
Findings table: severity (CVSS-style), CWE, location, exploit scenario, fix.
