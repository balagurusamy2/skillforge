---
name: arch-advisor
description: Evaluate architecture choices against the actual deployment environment, available tools, and industry standards (e.g., Cloud Run statelessness, local vs Redis distributed cache, DB pooling, queues, resilience). Use when evaluating infra/tool choices, scaling, caching, or cloud deployment patterns.
---
# Architecture Evaluator & Environment-Aware Advisor

Evaluate architectural options strictly against **what the target runtime and available tools support**, using industry standards—never generic textbook advice.

## Steps
1. **Inventory the real environment** (read `REPO_CONTEXT.md`, `Dockerfile`, `cloudbuild.yaml`, Helm/Terraform, `pom.xml`/`pyproject.toml`, or ask if missing):
   - **Compute / Runtime**: Cloud Run / AWS Lambda (stateless, scale-to-zero, horizontal autoscaling) vs GKE/EKS/K8s (long-lived pods) vs VM/Bare-metal.
   - **Data & Infra available**: Managed SQL (Cloud SQL/RDS), Redis/Memorystore, Pub/Sub/Kafka/SQS, Secret Manager, API Gateway.
   - **Constraints**: Cold-start budget, p95 latency, consistency (strong vs eventual), cost ceiling, compliance.
2. **Apply the Environment → Industry Standard Matrix** (adapt to the specific problem):
   - **Caching**:
     - *Cloud Run / Serverless / Multi-replica K8s*: Local in-memory cache (`Caffeine`, `functools.lru_cache`) is **only** safe for immutable/static reference data or short TTL (< 30s) where stale reads across instances are acceptable. For shared session state, rate limiting, idempotency keys, or mutable hot data → **Distributed Cache (Redis / Memorystore)** with explicit TTL, stampede protection, and fallback on cache outage.
     - *Single-instance / Read-only config*: Simple local in-memory cache (zero network hop, zero infra cost).
   - **Database Connections**:
     - *Cloud Run / Serverless*: Connection storms happen on scale-out → require **PgBouncer / Cloud SQL Auth Proxy / RDS Proxy** + bounded pool sizes (`max_overflow` capped).
   - **Async & Long-Running Work**:
     - *Cloud Run / HTTP services*: Never run unbounded background threads after returning HTTP 200 (CPU throttled after response). Offload to **Cloud Tasks / Pub/Sub / SQS / Celery+Redis** with idempotent consumers + DLQ.
   - **Resilience & Observability**:
     - Outbound HTTP: timeouts + bounded retries with jitter + circuit breaker (`Resilience4j` / `tenacity`).
     - Logs/Metrics: structured JSON logs (`structlog` / Logback JSON) + OpenTelemetry trace propagation.
3. **Score 2–3 concrete options** in one table: `Option | Fits Env? | Consistency | Latency | Cost | Ops Overhead | Verdict`.
4. **Recommend one option** with:
   - Why it fits this environment and available tools today.
   - What trigger would change the decision (e.g., "Move from local cache to Redis once RPS > 200 or replica count > 1 for mutable data").
   - If L2/L3 or infra-changing, record as an ADR in `docs/adr/NNNN-<slug>.md`.

## Output
Write or append to `docs/architecture/eval-<topic>.md` (or inside `{{FEATURES_DIR}}/NNN-<slug>/plan.md` when invoked during planning). Keep it concise and evidence-backed.
