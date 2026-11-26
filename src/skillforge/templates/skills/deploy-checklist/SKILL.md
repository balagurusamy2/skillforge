---
name: deploy-checklist
description: Prepare a service for deployment with Dockerfile, CI/CD pipeline, config, health checks, rollout and rollback plan. Use when containerising, writing a pipeline, or before a production release.
---
# Deploy checklist

## Build and package
- [ ] Multi-stage Dockerfile, non-root user, pinned base image, `.dockerignore`
- [ ] Image scanned (Trivy/Grype); SBOM generated
- [ ] Version = git SHA + semver tag

## Pipeline (GitHub Actions / Azure DevOps / Jenkins)
- [ ] Stages: lint → test → build → scan → deploy-dev → smoke → deploy-prod (manual approval)
- [ ] Secrets from the platform store; no secrets in YAML

## Runtime
- [ ] Liveness/readiness probes (`/actuator/health` or `/healthz`)
- [ ] Resource requests/limits, autoscaling rule
- [ ] Config per environment via env vars/ConfigMaps; feature flags for risky paths
- [ ] Dashboards and alerts on latency, error rate, saturation

## Release
- [ ] DB migrations backward compatible (expand → migrate → contract)
- [ ] Rollout: canary or blue/green; success metric and time window defined
- [ ] Rollback command written down and tested
- [ ] Release notes and on-call informed

## Output
Generate the missing files, then print this checklist with each item ticked or marked with what is missing.
